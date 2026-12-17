"""Forensic Evidence Repository service layer (upload, custody, verify, archive)."""

from __future__ import annotations

import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO
from urllib.parse import quote

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_evidence_vault_dir, get_max_evidence_upload_bytes
from app.core.rbac_catalog import INITIAL_ADMIN_ROLE_NAME
from app.core.storage import (
    LocalVaultStorageBackend,
    StagedUpload,
    StorageBackend,
    StorageEmptyFileError,
    StorageError,
    StorageObjectExistsError,
    StorageObjectNotFoundError,
    StoragePayloadTooLargeError,
)
from app.models.case import Case, CaseAssignment
from app.models.evidence import EvidenceCustodyEvent, EvidenceItem
from app.schemas.evidence import (
    EvidenceActorOut,
    EvidenceCustodyEventOut,
    EvidenceCustodyListResponse,
    EvidenceDeleteResponse,
    EvidenceDetailOut,
    EvidenceIntegrityOut,
    EvidenceListResponse,
    EvidenceOut,
    EvidenceUpdateRequest,
)
from app.services.audit_service import record_audit_event

if TYPE_CHECKING:
    from app.api.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)

EXTENSION_SPECS: dict[str, tuple[str, str]] = {
    "jpg": ("Image", "image/jpeg"),
    "jpeg": ("Image", "image/jpeg"),
    "png": ("Image", "image/png"),
    "webp": ("Image", "image/webp"),
    "mp4": ("Video", "video/mp4"),
    "mov": ("Video", "video/quicktime"),
    "avi": ("Video", "video/x-msvideo"),
    "pdf": ("Document", "application/pdf"),
    "docx": (
        "Document",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    "txt": ("Document", "text/plain"),
    "mp3": ("Audio", "audio/mpeg"),
    "wav": ("Audio", "audio/wav"),
}

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")


class EvidenceNotFoundError(Exception):
    """Raised when an evidence record or target case does not exist (HTTP 404)."""


class EvidenceAccessDeniedError(Exception):
    """Raised when the user lacks case-level access to evidence (HTTP 403)."""


class EvidenceValidationError(Exception):
    """Raised when upload metadata, file type, or signature validation fails (HTTP 400)."""


class EvidencePayloadTooLargeError(Exception):
    """Raised when uploaded file exceeds 100 MiB (HTTP 413)."""


class EvidenceStorageMissingError(Exception):
    """Raised when an evidence binary is missing from storage (HTTP 404)."""


class EvidencePersistenceError(Exception):
    """Raised on unexpected storage or database failure without leaking internals (HTTP 500)."""


@dataclass(frozen=True)
class DownloadPrepared:
    """Validated metadata and storage coordinates for streaming an evidence download."""

    evidence_id: uuid.UUID
    evidence_code: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    storage_object_key: str
    content_disposition: str


def get_default_storage_backend() -> StorageBackend:
    """Return the configured LocalVaultStorageBackend instance."""
    return LocalVaultStorageBackend(get_evidence_vault_dir())


def sanitize_original_filename(raw_filename: str | None) -> str:
    """Return a safe display/metadata filename without path separators or control chars."""
    base = Path(raw_filename or "evidence.bin").name
    cleaned = _CONTROL_CHAR_RE.sub("", base).strip()
    if not cleaned:
        cleaned = "evidence.bin"
    return cleaned[:255]


def build_content_disposition(filename: str) -> str:
    """Build an RFC 6266 safe Content-Disposition attachment header."""
    ascii_safe = "".join(
        ch if 32 <= ord(ch) < 127 and ch not in ('"', "\\", ";") else "_"
        for ch in filename
    ).strip() or "evidence.bin"
    utf8_encoded = quote(filename, safe="")
    return f"attachment; filename=\"{ascii_safe}\"; filename*=UTF-8''{utf8_encoded}"


def extract_safe_extension(filename: str) -> str:
    """Extract lowercase extension without leading dot."""
    suffix = Path(filename).suffix.lower().lstrip(".")
    if not suffix or len(suffix) > 16:
        return ""
    return suffix


def validate_file_signature(extension: str, staged: StagedUpload) -> tuple[str, str]:
    """Validate allowed extension and inspect magic bytes / container structure.

    Returns (evidence_type, canonical_mime_type).
    """
    if extension not in EXTENSION_SPECS:
        raise EvidenceValidationError(
            f"Unsupported evidence file extension '.{extension or 'none'}'."
        )

    evidence_type, canonical_mime = EXTENSION_SPECS[extension]
    head = staged.header_sample

    if extension in ("jpg", "jpeg"):
        if not head.startswith(b"\xff\xd8\xff"):
            raise EvidenceValidationError("File signature does not match JPEG image.")
    elif extension == "png":
        if not head.startswith(b"\x89PNG\r\n\x1a\n"):
            raise EvidenceValidationError("File signature does not match PNG image.")
    elif extension == "webp":
        if not (len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"):
            raise EvidenceValidationError("File signature does not match WEBP image.")
    elif extension == "pdf":
        if not head.startswith(b"%PDF-"):
            raise EvidenceValidationError("File signature does not match PDF document.")
    elif extension in ("mp4", "mov"):
        if not (len(head) >= 12 and head[4:8] == b"ftyp"):
            raise EvidenceValidationError(
                f"File signature does not match {extension.upper()} media container."
            )
    elif extension == "avi":
        if not (len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"AVI "):
            raise EvidenceValidationError("File signature does not match AVI video.")
    elif extension == "wav":
        if not (len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE"):
            raise EvidenceValidationError("File signature does not match WAV audio.")
    elif extension == "mp3":
        is_id3 = head.startswith(b"ID3")
        is_frame_sync = (
            len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0
        )
        if not (is_id3 or is_frame_sync):
            raise EvidenceValidationError("File signature does not match MP3 audio.")
    elif extension == "docx":
        if not head.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            raise EvidenceValidationError("File signature does not match DOCX archive.")
        try:
            with zipfile.ZipFile(staged.temp_path, "r") as zf:
                names = set(zf.namelist())
                if "[Content_Types].xml" not in names and "word/document.xml" not in names:
                    raise EvidenceValidationError(
                        "ZIP container does not contain valid DOCX structure."
                    )
        except zipfile.BadZipFile as exc:
            raise EvidenceValidationError("Corrupted or invalid DOCX archive.") from exc
    elif extension == "txt":
        if b"\x00" in head:
            raise EvidenceValidationError(
                "Binary null bytes detected in plain-text evidence file."
            )
        try:
            # Allow partial multi-byte UTF-8 boundary at the 8 KiB sample cut
            head.rstrip(b"\x80\x81\x82\x83\x84\x85\x86\x87\x88\x89\x8a\x8b\x8c\x8d\x8e\x8f"
                        b"\x90\x91\x92\x93\x94\x95\x96\x97\x98\x99\x9a\x9b\x9c\x9d\x9e\x9f"
                        b"\xa0\xa1\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xab\xac\xad\xae\xaf"
                        b"\xb0\xb1\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xbb\xbc\xbd\xbe\xbf").decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EvidenceValidationError(
                "Text evidence file is not valid UTF-8 plain text."
            ) from exc

    return evidence_type, canonical_mime


def _is_administrator(auth_ctx: AuthContext) -> bool:
    return INITIAL_ADMIN_ROLE_NAME in auth_ctx.roles


def _accessible_case_ids_subquery(user_id: uuid.UUID):
    assigned_case_ids = select(CaseAssignment.case_id).where(
        CaseAssignment.user_id == user_id,
        CaseAssignment.revoked_at.is_(None),
    )
    return select(Case.id).where(
        Case.deleted_at.is_(None),
        or_(
            Case.lead_investigator_id == user_id,
            Case.id.in_(assigned_case_ids),
        ),
    )


def _ensure_case_access(
    db: Session,
    *,
    case: Case,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> None:
    if _is_administrator(auth_ctx):
        return
    if case.lead_investigator_id == auth_ctx.user.id:
        return

    active_member = db.execute(
        select(CaseAssignment.id).where(
            CaseAssignment.case_id == case.id,
            CaseAssignment.user_id == auth_ctx.user.id,
            CaseAssignment.revoked_at.is_(None),
        )
    ).scalar_one_or_none()
    if active_member is not None:
        return

    record_audit_event(
        db,
        action="CASE_ACCESS_DENIED",
        entity_type="case",
        actor_id=auth_ctx.user.id,
        case_id=case.id,
        entity_code=case.case_code,
        details={"case_id": str(case.id), "path": path, "method": method},
        ip_address=ip_address,
    )
    db.commit()
    raise EvidenceAccessDeniedError(
        "You do not have access to this investigation case."
    )


def _load_active_case(db: Session, case_id: uuid.UUID) -> Case:
    case = db.execute(
        select(Case).where(Case.id == case_id, Case.deleted_at.is_(None))
    ).scalar_one_or_none()
    if case is None:
        raise EvidenceNotFoundError("Target investigation case was not found.")
    return case


def _load_active_evidence(
    db: Session,
    evidence_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> EvidenceItem:
    stmt = (
        select(EvidenceItem)
        .options(
            selectinload(EvidenceItem.uploaded_by),
            selectinload(EvidenceItem.case),
        )
        .where(
            EvidenceItem.id == evidence_id,
            EvidenceItem.deleted_at.is_(None),
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    item = db.execute(stmt).scalar_one_or_none()
    if item is None or item.case is None or item.case.deleted_at is not None:
        raise EvidenceNotFoundError("Evidence record not found.")
    return item


def _allocate_evidence_code(db: Session) -> str:
    seq_val = db.execute(text("SELECT nextval('public.seq_evidence_code')")).scalar_one()
    return f"TE-EVD-{int(seq_val):04d}"


def _serialize_custody_event(event: EvidenceCustodyEvent) -> EvidenceCustodyEventOut:
    return EvidenceCustodyEventOut(
        id=event.id,
        evidence_id=event.evidence_id,
        event_type=event.event_type,
        actor_id=event.actor_id,
        actor=EvidenceActorOut.model_validate(event.actor),
        description=event.description,
        occurred_at=event.occurred_at,
    )


def _serialize_evidence(
    item: EvidenceItem,
    *,
    duplicate_warning: str | None = None,
) -> EvidenceOut:
    return EvidenceOut(
        id=item.id,
        evidence_code=item.evidence_code,
        case_id=item.case_id,
        live_session_id=item.live_session_id,
        evidence_name=item.evidence_name,
        original_filename=item.original_filename,
        file_extension=item.file_extension,
        mime_type=item.mime_type,
        evidence_type=item.evidence_type,  # type: ignore[arg-type]
        capture_source=item.capture_source,
        description=item.description,
        collection_location=item.collection_location,
        collection_datetime=item.collection_datetime,
        uploaded_by_id=item.uploaded_by_id,
        uploaded_by=EvidenceActorOut.model_validate(item.uploaded_by),
        file_size_bytes=item.file_size_bytes,
        sha256_hash=item.sha256_hash,
        storage_backend=item.storage_backend,
        status=item.status,  # type: ignore[arg-type]
        uploaded_at=item.uploaded_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
        duplicate_warning=duplicate_warning,
    )


def _serialize_json_value(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def upload_evidence(
    db: Session,
    *,
    storage: StorageBackend,
    file_stream: BinaryIO,
    raw_filename: str | None,
    case_id: uuid.UUID,
    evidence_name: str,
    description: str,
    collection_location: str,
    collection_datetime: datetime | None,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceOut:
    """Validate, stream-hash, store unchanged original file, and register metadata."""
    cleaned_name = evidence_name.strip()
    cleaned_desc = description.strip()
    cleaned_loc = collection_location.strip()

    if not cleaned_name or len(cleaned_name) > 255:
        raise EvidenceValidationError("Evidence name is required (max 255 chars).")
    if len(cleaned_desc) < 6:
        raise EvidenceValidationError("Description must be at least 6 characters.")
    if not cleaned_loc or len(cleaned_loc) > 255:
        raise EvidenceValidationError(
            "Collection location is required (max 255 chars)."
        )

    case = _load_active_case(db, case_id)
    _ensure_case_access(
        db,
        case=case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    safe_filename = sanitize_original_filename(raw_filename)
    extension = extract_safe_extension(safe_filename)
    if extension not in EXTENSION_SPECS:
        raise EvidenceValidationError(
            f"Unsupported evidence file extension '.{extension or 'none'}'."
        )

    max_bytes = get_max_evidence_upload_bytes()
    staged: StagedUpload | None = None
    object_key: str | None = None
    finalized = False

    try:
        staged = storage.stage_upload(file_stream, max_bytes=max_bytes)
        file_size_bytes = staged.file_size_bytes
        sha256_hash = staged.sha256_hash
        evidence_type, canonical_mime = validate_file_signature(extension, staged)

        # Duplicate SHA-256 check scoped ONLY to accessible active cases
        dup_conditions = [
            EvidenceItem.deleted_at.is_(None),
            EvidenceItem.sha256_hash == sha256_hash,
        ]
        if not _is_administrator(auth_ctx):
            dup_conditions.append(
                EvidenceItem.case_id.in_(_accessible_case_ids_subquery(auth_ctx.user.id))
            )
        dup_count = int(
            db.execute(
                select(func.count(EvidenceItem.id)).where(*dup_conditions)
            ).scalar_one()
        )
        duplicate_warning = (
            f"Identical SHA-256 content already exists in {dup_count} accessible evidence record(s)."
            if dup_count > 0
            else None
        )

        evidence_id = uuid.uuid4()
        evidence_code = _allocate_evidence_code(db)
        object_key = f"cases/{case.id}/{evidence_id}.{extension}"

        storage.finalize_staged(staged, object_key)
        finalized = True
        staged = None

        now = datetime.now(timezone.utc)
        item = EvidenceItem(
            id=evidence_id,
            evidence_code=evidence_code,
            case_id=case.id,
            live_session_id=None,
            evidence_name=cleaned_name,
            original_filename=safe_filename,
            file_extension=extension,
            mime_type=canonical_mime,
            evidence_type=evidence_type,
            capture_source="MANUAL_UPLOAD",
            description=cleaned_desc,
            collection_location=cleaned_loc,
            collection_datetime=collection_datetime,
            uploaded_by_id=auth_ctx.user.id,
            file_size_bytes=file_size_bytes,
            sha256_hash=sha256_hash,
            storage_backend=storage.backend_name,
            storage_object_key=object_key,
            status="Registered",
            uploaded_at=now,
            created_at=now,
            updated_at=now,
        )
        item.uploaded_by = auth_ctx.user
        db.add(item)
        db.flush()

        custody = EvidenceCustodyEvent(
            id=uuid.uuid4(),
            evidence_id=item.id,
            event_type="UPLOADED",
            actor_id=auth_ctx.user.id,
            description=(
                f"Original {evidence_type} file '{safe_filename}' ({file_size_bytes} bytes, "
                f"SHA-256 {sha256_hash}) uploaded and stored unchanged."
            ),
            occurred_at=now,
        )
        db.add(custody)

        record_audit_event(
            db,
            action="EVIDENCE_UPLOADED",
            entity_type="evidence",
            actor_id=auth_ctx.user.id,
            case_id=case.id,
            entity_code=item.evidence_code,
            details={
                "evidence_id": str(item.id),
                "evidence_code": item.evidence_code,
                "evidence_type": evidence_type,
                "file_extension": extension,
                "file_size_bytes": file_size_bytes,
                "sha256_hash": sha256_hash,
                "storage_backend": storage.backend_name,
                "duplicate_detected": dup_count > 0,
            },
            ip_address=ip_address,
        )
        db.commit()
        return _serialize_evidence(item, duplicate_warning=duplicate_warning)
    except StoragePayloadTooLargeError as exc:
        storage.cleanup_staged(staged)
        db.rollback()
        raise EvidencePayloadTooLargeError(str(exc)) from exc
    except StorageEmptyFileError as exc:
        storage.cleanup_staged(staged)
        db.rollback()
        raise EvidenceValidationError(str(exc)) from exc
    except (EvidenceValidationError, EvidenceNotFoundError, EvidenceAccessDeniedError):
        storage.cleanup_staged(staged)
        db.rollback()
        raise
    except StorageObjectExistsError as exc:
        storage.cleanup_staged(staged)
        db.rollback()
        raise EvidencePersistenceError("Storage object collision occurred.") from exc
    except (StorageError, SQLAlchemyError) as exc:
        storage.cleanup_staged(staged)
        db.rollback()
        if finalized and object_key is not None:
            storage.delete_uncommitted_object(object_key)
        raise EvidencePersistenceError("Unable to register evidence item.") from exc


def list_evidence(
    db: Session,
    *,
    auth_ctx: AuthContext,
    page: int = 1,
    page_size: int = 20,
    case_id: uuid.UUID | None = None,
    evidence_type: str | None = None,
    status_filter: str | None = None,
    search: str | None = None,
) -> EvidenceListResponse:
    """List active evidence items scoped to cases the user is authorized to access."""
    conditions = [
        EvidenceItem.deleted_at.is_(None),
        Case.deleted_at.is_(None),
    ]

    if not _is_administrator(auth_ctx):
        conditions.append(
            EvidenceItem.case_id.in_(_accessible_case_ids_subquery(auth_ctx.user.id))
        )

    if case_id is not None:
        conditions.append(EvidenceItem.case_id == case_id)
    if evidence_type:
        conditions.append(EvidenceItem.evidence_type == evidence_type)
    if status_filter:
        conditions.append(EvidenceItem.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                EvidenceItem.evidence_code.ilike(pattern),
                EvidenceItem.evidence_name.ilike(pattern),
                EvidenceItem.original_filename.ilike(pattern),
                EvidenceItem.sha256_hash.ilike(pattern),
            )
        )

    total = int(
        db.execute(
            select(func.count(EvidenceItem.id))
            .join(Case, EvidenceItem.case_id == Case.id)
            .where(*conditions)
        ).scalar_one()
    )
    stmt = (
        select(EvidenceItem)
        .join(Case, EvidenceItem.case_id == Case.id)
        .options(selectinload(EvidenceItem.uploaded_by))
        .where(*conditions)
        .order_by(EvidenceItem.uploaded_at.desc(), EvidenceItem.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).scalars().all()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return EvidenceListResponse(
        items=[_serialize_evidence(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_evidence_details(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceDetailOut:
    """Retrieve evidence metadata and append-only custody history."""
    item = _load_active_evidence(db, evidence_id)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    custody_rows = (
        db.execute(
            select(EvidenceCustodyEvent)
            .options(selectinload(EvidenceCustodyEvent.actor))
            .where(EvidenceCustodyEvent.evidence_id == item.id)
            .order_by(EvidenceCustodyEvent.occurred_at.desc())
        )
        .scalars()
        .all()
    )
    base = _serialize_evidence(item)
    return EvidenceDetailOut(
        **base.model_dump(),
        custody_events=[_serialize_custody_event(e) for e in custody_rows],
    )


def prepare_evidence_download(
    db: Session,
    *,
    storage: StorageBackend,
    evidence_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> DownloadPrepared:
    """Authorize, verify object existence, log DOWNLOAD_REQUESTED, and return coordinates."""
    item = _load_active_evidence(db, evidence_id)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    if not storage.exists(item.storage_object_key):
        raise EvidenceStorageMissingError(
            "Stored evidence object is missing from the vault."
        )

    now = datetime.now(timezone.utc)
    try:
        custody = EvidenceCustodyEvent(
            id=uuid.uuid4(),
            evidence_id=item.id,
            event_type="DOWNLOAD_REQUESTED",
            actor_id=auth_ctx.user.id,
            description=(
                f"Authenticated download requested for '{item.original_filename}' "
                f"(SHA-256 {item.sha256_hash})."
            ),
            occurred_at=now,
        )
        db.add(custody)
        record_audit_event(
            db,
            action="EVIDENCE_DOWNLOADED",
            entity_type="evidence",
            actor_id=auth_ctx.user.id,
            case_id=item.case_id,
            entity_code=item.evidence_code,
            details={
                "evidence_id": str(item.id),
                "evidence_code": item.evidence_code,
                "event": "download_requested",
                "file_size_bytes": item.file_size_bytes,
            },
            ip_address=ip_address,
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise EvidencePersistenceError("Unable to record download custody event.") from exc

    return DownloadPrepared(
        evidence_id=item.id,
        evidence_code=item.evidence_code,
        original_filename=item.original_filename,
        mime_type=item.mime_type,
        file_size_bytes=item.file_size_bytes,
        storage_object_key=item.storage_object_key,
        content_disposition=build_content_disposition(item.original_filename),
    )


_AI_ENGINE_PYTHON = (
    Path(__file__).resolve().parents[3]
    / "ai-engine"
    / ".venv"
    / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
)


def _extract_png_frame_from_file(video_path: Path, timestamp_seconds: float) -> bytes:
    """Extract a single PNG frame from a staged read-only video copy using FFmpeg or OpenCV."""
    ts_str = f"{timestamp_seconds:.3f}"
    ffmpeg_bin = os.getenv("FFMPEG_BIN") or shutil.which("ffmpeg")
    if ffmpeg_bin:
        try:
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-ss",
                    ts_str,
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
                return proc.stdout
        except (OSError, subprocess.SubprocessError):
            pass

    ai_python = Path(os.getenv("THIRDEYE_AI_PYTHON") or _AI_ENGINE_PYTHON)
    if not ai_python.is_file():
        raise EvidenceValidationError(
            "Backend frame extraction tool (FFmpeg/OpenCV) is unavailable."
        )

    cv2_script = (
        "import sys, cv2\n"
        "path, ts = sys.argv[1], float(sys.argv[2])\n"
        "cap = cv2.VideoCapture(path)\n"
        "if not cap.isOpened():\n"
        "    sys.exit(2)\n"
        "fps = cap.get(cv2.CAP_PROP_FPS) or 0.0\n"
        "total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0\n"
        "if ts > 0:\n"
        "    cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)\n"
        "ok, frame = cap.read()\n"
        "if not ok and total > 1:\n"
        "    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0.0, total - 1.0))\n"
        "    ok, frame = cap.read()\n"
        "cap.release()\n"
        "if not ok or frame is None:\n"
        "    sys.exit(3)\n"
        "enc_ok, buf = cv2.imencode('.png', frame)\n"
        "if not enc_ok:\n"
        "    sys.exit(4)\n"
        "sys.stdout.buffer.write(buf.tobytes())\n"
    )
    try:
        proc = subprocess.run(
            [str(ai_python), "-c", cv2_script, str(video_path), ts_str],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise EvidenceValidationError(
            "Unable to extract video frame at the requested timestamp."
        ) from exc

    if proc.returncode != 0 or not proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise EvidenceValidationError(
            "Unable to decode video frame at the requested timestamp."
        )
    return proc.stdout


def extract_video_frame(
    db: Session,
    *,
    storage: StorageBackend,
    evidence_id: uuid.UUID,
    timestamp_seconds: float,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> tuple[bytes, str]:
    """Extract a single PNG frame from an authorized Video evidence item without altering original bytes."""
    if not math.isfinite(timestamp_seconds) or timestamp_seconds < 0.0 or timestamp_seconds > 86400.0:
        raise EvidenceValidationError("Timestamp must be between 0 and 86400 seconds.")

    item = _load_active_evidence(db, evidence_id)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    if item.evidence_type != "Video":
        raise EvidenceValidationError(
            "Frame extraction is supported only for Video evidence items."
        )

    if not storage.exists(item.storage_object_key):
        raise EvidenceStorageMissingError(
            "Stored evidence object is missing from the vault."
        )

    ext = (item.file_extension or "mp4").lstrip(".")
    with tempfile.TemporaryDirectory(prefix="thirdeye_frame_") as tmp_dir:
        staged_video = Path(tmp_dir) / f"source.{ext}"
        with staged_video.open("wb") as out_f:
            for chunk in storage.open_stream(item.storage_object_key):
                out_f.write(chunk)
        png_bytes = _extract_png_frame_from_file(staged_video, timestamp_seconds)

    try:
        record_audit_event(
            db,
            actor_id=auth_ctx.user.id,
            case_id=item.case_id,
            entity_type="evidence",
            entity_code=item.evidence_code,
            action="EVIDENCE_FRAME_EXTRACTED",
            details={
                "evidence_id": str(item.id),
                "evidence_code": item.evidence_code,
                "timestamp_seconds": round(timestamp_seconds, 3),
            },
            ip_address=ip_address,
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()

    filename = f"{item.evidence_code}-frame-{timestamp_seconds:.3f}s.png"
    return png_bytes, filename


def update_evidence_metadata(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    payload: EvidenceUpdateRequest,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceOut:
    """Update only audited descriptive/lifecycle fields; immutable provenance is protected."""
    item = _load_active_evidence(db, evidence_id, for_update=True)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return _serialize_evidence(item)

    now = datetime.now(timezone.utc)
    changed_fields: dict[str, dict[str, Any]] = {}
    old_status = item.status

    for field_name, new_value in updates.items():
        old_value = getattr(item, field_name)
        if old_value != new_value:
            setattr(item, field_name, new_value)
            changed_fields[field_name] = {
                "old": _serialize_json_value(old_value),
                "new": _serialize_json_value(new_value),
            }

    if changed_fields:
        item.updated_at = now
        if "status" in changed_fields:
            db.add(
                EvidenceCustodyEvent(
                    id=uuid.uuid4(),
                    evidence_id=item.id,
                    event_type="STATUS_CHANGED",
                    actor_id=auth_ctx.user.id,
                    description=(
                        f"Status changed from '{old_status}' to '{item.status}'."
                    ),
                    occurred_at=now,
                )
            )
        non_status = [k for k in changed_fields if k != "status"]
        if non_status:
            db.add(
                EvidenceCustodyEvent(
                    id=uuid.uuid4(),
                    evidence_id=item.id,
                    event_type="METADATA_UPDATED",
                    actor_id=auth_ctx.user.id,
                    description=(
                        f"Descriptive metadata updated ({', '.join(non_status)})."
                    ),
                    occurred_at=now,
                )
            )
        record_audit_event(
            db,
            action="EVIDENCE_UPDATED",
            entity_type="evidence",
            actor_id=auth_ctx.user.id,
            case_id=item.case_id,
            entity_code=item.evidence_code,
            details={"changed_fields": changed_fields},
            ip_address=ip_address,
        )

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise EvidencePersistenceError("Unable to update evidence metadata.") from exc

    return _serialize_evidence(item)


def soft_delete_evidence(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceDeleteResponse:
    """Audited soft-delete/archival; never deletes DB row or stored original binary."""
    item = _load_active_evidence(db, evidence_id, for_update=True)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    now = datetime.now(timezone.utc)
    try:
        item.status = "Archived"
        item.deleted_at = now
        item.deleted_by_id = auth_ctx.user.id
        item.updated_at = now

        db.add(
            EvidenceCustodyEvent(
                id=uuid.uuid4(),
                evidence_id=item.id,
                event_type="ARCHIVED",
                actor_id=auth_ctx.user.id,
                description=(
                    f"Evidence {item.evidence_code} archived / soft-deleted; "
                    "original binary and audit trail preserved."
                ),
                occurred_at=now,
            )
        )
        record_audit_event(
            db,
            action="EVIDENCE_SOFT_DELETED",
            entity_type="evidence",
            actor_id=auth_ctx.user.id,
            case_id=item.case_id,
            entity_code=item.evidence_code,
            details={
                "evidence_id": str(item.id),
                "evidence_code": item.evidence_code,
                "deleted_at": now.isoformat(),
                "deleted_by_id": str(auth_ctx.user.id),
            },
            ip_address=ip_address,
        )
        db.commit()
        return EvidenceDeleteResponse(
            id=item.id,
            evidence_code=item.evidence_code,
            status="Archived",
            deleted_at=now,
            deleted_by_id=auth_ctx.user.id,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise EvidencePersistenceError("Unable to archive evidence item.") from exc


def verify_evidence_integrity(
    db: Session,
    *,
    storage: StorageBackend,
    evidence_id: uuid.UUID,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceIntegrityOut:
    """Stream stored original bytes, recompute SHA-256 & size, and log outcome."""
    item = _load_active_evidence(db, evidence_id)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    now = datetime.now(timezone.utc)
    computed_sha256: str | None = None
    computed_size: int | None = None

    try:
        computed_sha256, computed_size = storage.compute_sha256_and_size(
            item.storage_object_key
        )
        if (
            computed_sha256 == item.sha256_hash
            and computed_size == item.file_size_bytes
        ):
            integrity_status = "VERIFIED"
            custody_type = "INTEGRITY_VERIFIED"
            audit_action = "EVIDENCE_INTEGRITY_VERIFIED"
            desc = (
                f"SHA-256 integrity verified ({computed_sha256}, {computed_size} bytes)."
            )
        else:
            integrity_status = "MISMATCH"
            custody_type = "INTEGRITY_MISMATCH"
            audit_action = "EVIDENCE_INTEGRITY_MISMATCH"
            desc = (
                f"Integrity mismatch detected: expected SHA-256 {item.sha256_hash} "
                f"({item.file_size_bytes} bytes), computed {computed_sha256} ({computed_size} bytes)."
            )
    except StorageObjectNotFoundError:
        integrity_status = "MISSING"
        custody_type = "INTEGRITY_OBJECT_MISSING"
        audit_action = "EVIDENCE_INTEGRITY_MISMATCH"
        desc = (
            f"Stored original object missing during integrity check "
            f"(expected SHA-256 {item.sha256_hash})."
        )

    custody_id = uuid.uuid4()
    try:
        db.add(
            EvidenceCustodyEvent(
                id=custody_id,
                evidence_id=item.id,
                event_type=custody_type,
                actor_id=auth_ctx.user.id,
                description=desc,
                occurred_at=now,
            )
        )
        record_audit_event(
            db,
            action=audit_action,
            entity_type="evidence",
            actor_id=auth_ctx.user.id,
            case_id=item.case_id,
            entity_code=item.evidence_code,
            details={
                "evidence_id": str(item.id),
                "integrity_status": integrity_status,
                "expected_sha256": item.sha256_hash,
                "computed_sha256": computed_sha256,
                "expected_size_bytes": item.file_size_bytes,
                "computed_size_bytes": computed_size,
            },
            ip_address=ip_address,
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise EvidencePersistenceError(
            "Unable to record integrity verification result."
        ) from exc

    return EvidenceIntegrityOut(
        evidence_id=item.id,
        evidence_code=item.evidence_code,
        integrity_status=integrity_status,  # type: ignore[arg-type]
        expected_sha256=item.sha256_hash,
        computed_sha256=computed_sha256,
        expected_size_bytes=item.file_size_bytes,
        computed_size_bytes=computed_size,
        verified_at=now,
        custody_event_id=custody_id,
    )


def list_evidence_custody(
    db: Session,
    *,
    evidence_id: uuid.UUID,
    page: int = 1,
    page_size: int = 50,
    auth_ctx: AuthContext,
    ip_address: str | None,
    path: str,
    method: str,
) -> EvidenceCustodyListResponse:
    """Return paginated append-only custody events in chronological order."""
    item = _load_active_evidence(db, evidence_id)
    _ensure_case_access(
        db,
        case=item.case,
        auth_ctx=auth_ctx,
        ip_address=ip_address,
        path=path,
        method=method,
    )

    total = int(
        db.execute(
            select(func.count(EvidenceCustodyEvent.id)).where(
                EvidenceCustodyEvent.evidence_id == item.id
            )
        ).scalar_one()
    )
    rows = (
        db.execute(
            select(EvidenceCustodyEvent)
            .options(selectinload(EvidenceCustodyEvent.actor))
            .where(EvidenceCustodyEvent.evidence_id == item.id)
            .order_by(EvidenceCustodyEvent.occurred_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return EvidenceCustodyListResponse(
        evidence_id=item.id,
        items=[_serialize_custody_event(e) for e in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
