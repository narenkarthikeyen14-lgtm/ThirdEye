"""Standalone backend AI worker service for processing queued analysis records."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_max_evidence_upload_bytes
from app.core.storage import (
    StagedUpload,
    StorageBackend,
    StorageError,
    StorageObjectNotFoundError,
)
from app.models.analysis import AiAnalysisRecord, AnalysisDerivative
from app.models.evidence import EvidenceItem
from app.services.audit_service import record_audit_event
from app.services.evidence_service import (
    extract_safe_extension,
    get_default_storage_backend,
    sanitize_original_filename,
    validate_file_signature,
)

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_AI_PYTHON = (
    _REPO_ROOT
    / "ai-engine"
    / ".venv"
    / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
)
_DEFAULT_AI_SRC = _REPO_ROOT / "ai-engine" / "src"

PipelineRunner = Callable[[dict[str, Any]], dict[str, Any]]


def _sanitize_error_message(raw_message: str, *, max_len: int = 300) -> str:
    """Return a safe, bounded processing error without leaking local paths or SQL."""
    cleaned = " ".join(raw_message.strip().split())
    for marker in ("SELECT ", "INSERT ", "UPDATE ", "DELETE ", "Traceback", "D:\\", "C:\\", "/"):
        if marker in cleaned:
            cleaned = cleaned.split(marker, 1)[0].strip()
    if not cleaned:
        return "AI analysis processing failed."
    return cleaned[:max_len]


def default_ai_engine_subprocess_runner(
    request_payload: dict[str, Any],
    *,
    timeout_seconds: float = 180.0,
) -> dict[str, Any]:
    """Invoke the isolated ai-engine/.venv CLI bridge to run real Deep Learning inference."""
    ai_python = Path(os.getenv("THIRDEYE_AI_PYTHON") or _DEFAULT_AI_PYTHON)
    if not ai_python.is_file():
        raise RuntimeError("Dedicated AI engine Python environment is not available.")

    env = os.environ.copy()
    existing_pp = env.get("PYTHONPATH", "")
    ai_src_str = str(_DEFAULT_AI_SRC)
    env["PYTHONPATH"] = f"{ai_src_str}{os.pathsep}{existing_pp}" if existing_pp else ai_src_str

    try:
        proc = subprocess.run(
            [str(ai_python), "-m", "thirdeye_ai.worker.cli"],
            input=json.dumps(request_payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("AI engine subprocess timed out.") from exc
    except OSError as exc:
        raise RuntimeError("Failed to launch AI engine subprocess.") from exc
    except subprocess.SubprocessError as exc:
        raise RuntimeError("AI engine subprocess execution failed.") from exc

    if proc.returncode != 0:
        err_line = (proc.stderr or "AI engine execution failed.").splitlines()[-1]
        raise RuntimeError(_sanitize_error_message(err_line))

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("AI engine returned invalid JSON output.") from exc


def claim_next_queued_analysis(db: Session) -> AiAnalysisRecord | None:
    """Atomically claim one eligible Queued AI_ENGINE_PRELIMINARY analysis via SKIP LOCKED."""
    stmt = (
        select(AiAnalysisRecord)
        .where(
            AiAnalysisRecord.processing_status == "Queued",
            AiAnalysisRecord.ai_inference_mode == "AI_ENGINE_PRELIMINARY",
            AiAnalysisRecord.deleted_at.is_(None),
        )
        .order_by(AiAnalysisRecord.created_at.asc())
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    record = db.execute(stmt).scalar_one_or_none()
    if record is None:
        return None

    record.processing_status = "Processing"
    record.processing_error = None
    record.preliminary_results_json = None
    record.model_version = None

    record_audit_event(
        db,
        actor_id=record.created_by_id,
        case_id=record.case_id,
        entity_type="ai_analysis",
        entity_code=record.analysis_code,
        action="AI_ANALYSIS_PROCESSING_STARTED",
        ip_address=None,
        details={
            "analysis_id": str(record.id),
            "modality": record.modality,
            "inference_mode": record.ai_inference_mode,
        },
    )
    db.commit()
    db.refresh(record)
    return record


def _mark_analysis_failed(
    db: Session,
    *,
    analysis_id: uuid.UUID,
    error_message: str,
) -> AiAnalysisRecord | None:
    """Transition a Processing analysis record to Failed with a sanitized error and audit event."""
    db.rollback()
    record = db.execute(
        select(AiAnalysisRecord)
        .where(AiAnalysisRecord.id == analysis_id, AiAnalysisRecord.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if record is None or record.processing_status != "Processing":
        return record

    safe_err = _sanitize_error_message(error_message)
    record.processing_status = "Failed"
    record.processing_error = safe_err
    record_audit_event(
        db,
        actor_id=record.created_by_id,
        case_id=record.case_id,
        entity_type="ai_analysis",
        entity_code=record.analysis_code,
        action="AI_ANALYSIS_FAILED",
        ip_address=None,
        details={
            "analysis_id": str(record.id),
            "modality": record.modality,
            "error": safe_err,
        },
    )
    db.commit()
    db.refresh(record)
    return record


def _stage_and_verify_source_evidence(
    storage: StorageBackend,
    *,
    evidence: EvidenceItem,
    expected_sha256: str,
    temp_dir: Path,
) -> tuple[Path, str]:
    """Stream source evidence to a temporary working copy and verify SHA-256."""
    safe_name = sanitize_original_filename(evidence.original_filename)
    ext = extract_safe_extension(safe_name)
    work_path = temp_dir / f"source.{ext}"

    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        with work_path.open("wb") as out_f:
            for chunk in storage.open_stream(evidence.storage_object_key):
                out_f.write(chunk)
                hasher.update(chunk)
                total_bytes += len(chunk)
    except StorageObjectNotFoundError as exc:
        raise ValueError("Source evidence file is unavailable in storage.") from exc
    except StorageError as exc:
        raise ValueError("Failed to read source evidence from storage.") from exc

    computed_sha = hasher.hexdigest()
    if (
        total_bytes <= 0
        or computed_sha != expected_sha256.lower()
        or computed_sha != evidence.sha256_hash.lower()
    ):
        raise ValueError("Source evidence SHA-256 integrity verification failed.")
    return work_path, ext


def _persist_derivatives(
    db: Session,
    *,
    record: AiAnalysisRecord,
    storage: StorageBackend,
    derivative_specs: list[dict[str, Any]],
) -> list[str]:
    """Stage, validate, and atomically finalize AI-generated derivatives with rollback tracking."""
    finalized_keys: list[str] = []
    max_bytes = get_max_evidence_upload_bytes()

    for item in derivative_specs:
        file_path = Path(str(item["file_path"]))
        raw_filename = str(item["filename"])
        ext = extract_safe_extension(sanitize_original_filename(raw_filename))

        staged: StagedUpload | None = None
        try:
            with file_path.open("rb") as handle:
                staged = storage.stage_upload(handle, max_bytes=max_bytes)

            _ev_type, canonical_mime = validate_file_signature(ext, staged)
            derivative_id = uuid.uuid4()
            object_key = f"derivatives/{record.case_id}/{record.id}/{derivative_id}.{ext}"
            storage.finalize_staged(staged, object_key)
            finalized_keys.append(object_key)

            ts_formatted = item.get("timestamp_formatted")
            if isinstance(ts_formatted, str) and len(ts_formatted) > 16:
                ts_formatted = ts_formatted[:16]

            deriv = AnalysisDerivative(
                id=derivative_id,
                analysis_id=record.id,
                derivative_type=str(item["derivative_type"]),
                frame_code=item.get("frame_code"),
                timestamp_seconds=item.get("timestamp_seconds"),
                timestamp_formatted=ts_formatted,
                event_category=item.get("event_category"),
                storage_backend=storage.backend_name,
                storage_object_key=object_key,
                sha256_hash=staged.sha256_hash,
                file_size_bytes=staged.file_size_bytes,
                mime_type=canonical_mime,
                note=item.get("note"),
                source_origin="SYSTEM_GENERATED",
                review_status="Pending Review",
            )
            db.add(deriv)
        finally:
            storage.cleanup_staged(staged)

    return finalized_keys


def process_claimed_analysis(
    db: Session,
    *,
    record: AiAnalysisRecord,
    storage: StorageBackend,
    runner: PipelineRunner | None = None,
) -> AiAnalysisRecord:
    """Execute the AI pipeline for an already-claimed Processing analysis record."""
    exec_runner = runner or default_ai_engine_subprocess_runner
    finalized_keys: list[str] = []

    with tempfile.TemporaryDirectory(prefix="thirdeye_worker_") as tmp_str:
        tmp_dir = Path(tmp_str)
        out_dir = tmp_dir / "derivatives"
        out_dir.mkdir(parents=True, exist_ok=True)

        try:
            evidence = db.execute(
                select(EvidenceItem).where(
                    EvidenceItem.id == record.evidence_id,
                    EvidenceItem.case_id == record.case_id,
                    EvidenceItem.deleted_at.is_(None),
                )
            ).scalar_one_or_none()
            if evidence is None:
                raise ValueError("Associated evidence item is missing or archived.")

            work_path, ext = _stage_and_verify_source_evidence(
                storage,
                evidence=evidence,
                expected_sha256=record.source_sha256,
                temp_dir=tmp_dir,
            )

            enhancements = record.enhancements_json or {}
            run_authenticity = bool(enhancements.get("run_authenticity", True))
            confidence_threshold = float(enhancements.get("confidence_threshold", 0.5))

            ai_output = exec_runner(
                {
                    "analysis_id": str(record.id),
                    "modality": record.modality,
                    "source_path": str(work_path),
                    "declared_extension": ext,
                    "output_dir": str(out_dir),
                    "run_authenticity": run_authenticity,
                    "confidence_threshold": confidence_threshold,
                }
            )

            # Re-check record status before committing in case it was cancelled mid-run
            fresh = db.execute(
                select(AiAnalysisRecord)
                .where(AiAnalysisRecord.id == record.id, AiAnalysisRecord.deleted_at.is_(None))
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if fresh is None or fresh.processing_status != "Processing":
                db.rollback()
                return fresh or record

            finalized_keys = _persist_derivatives(
                db,
                record=fresh,
                storage=storage,
                derivative_specs=list(ai_output.get("derivatives") or []),
            )

            fresh.model_version = str(ai_output.get("model_version") or "unknown")[:64]
            fresh.preliminary_results_json = dict(ai_output.get("preliminary_results_json") or {})
            fresh.processing_status = "Completed"
            fresh.processing_error = None

            record_audit_event(
                db,
                actor_id=fresh.created_by_id,
                case_id=fresh.case_id,
                entity_type="ai_analysis",
                entity_code=fresh.analysis_code,
                action="AI_ANALYSIS_COMPLETED",
                ip_address=None,
                details={
                    "analysis_id": str(fresh.id),
                    "modality": fresh.modality,
                    "model_version": fresh.model_version,
                    "derivative_count": len(finalized_keys),
                },
            )
            db.commit()
            db.refresh(fresh)
            return fresh

        except (
            ValueError,
            RuntimeError,
            StorageError,
            SQLAlchemyError,
            KeyError,
            subprocess.SubprocessError,
            OSError,
        ) as exc:
            for key in finalized_keys:
                storage.delete_uncommitted_object(key)
            logger.warning(
                "AI worker failed for analysis %s: %s",
                record.id,
                _sanitize_error_message(str(exc)),
            )
            failed = _mark_analysis_failed(
                db,
                analysis_id=record.id,
                error_message=str(exc),
            )
            return failed or record


def run_once(
    session_factory: sessionmaker[Session],
    *,
    storage: StorageBackend | None = None,
    runner: PipelineRunner | None = None,
) -> AiAnalysisRecord | None:
    """Claim and process at most one queued AI analysis using a fresh DB session."""
    vault = storage or get_default_storage_backend()
    with session_factory() as db:
        claimed = claim_next_queued_analysis(db)
        if claimed is None:
            return None
        return process_claimed_analysis(
            db,
            record=claimed,
            storage=vault,
            runner=runner,
        )


def run_worker_loop(
    session_factory: sessionmaker[Session],
    *,
    stop_event: threading.Event,
    poll_interval_seconds: float = 2.0,
    storage: StorageBackend | None = None,
    runner: PipelineRunner | None = None,
) -> None:
    """Continuously poll for queued AI analyses until stop_event is set."""
    logger.info("AI worker loop started (poll_interval=%.2fs).", poll_interval_seconds)
    while not stop_event.is_set():
        try:
            processed = run_once(
                session_factory,
                storage=storage,
                runner=runner,
            )
        except Exception:
            logger.exception("AI worker iteration failed; retrying after poll interval.")
            stop_event.wait(poll_interval_seconds)
            continue

        if processed is None:
            stop_event.wait(poll_interval_seconds)
    logger.info("AI worker loop stopped.")
