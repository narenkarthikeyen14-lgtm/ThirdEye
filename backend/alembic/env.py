"""Alembic migration environment for ThirdEye backend."""

import importlib
import pkgutil
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Ensure backend/ is importable regardless of current working directory
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import (  # noqa: E402
    get_migration_database_url,
    has_placeholder_password,
)
from app.core.database import Base  # noqa: E402


def _load_models() -> None:
    """Discover and import SQLAlchemy models under backend/app/models/ when present."""
    models_dir = BACKEND_DIR / "app" / "models"
    if not models_dir.is_dir():
        return

    try:
        models_pkg = importlib.import_module("app.models")
    except ModuleNotFoundError:
        return

    pkg_paths = getattr(models_pkg, "__path__", None)
    if not pkg_paths:
        return

    for module_info in pkgutil.iter_modules(pkg_paths, prefix="app.models."):
        importlib.import_module(module_info.name)


_load_models()

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _get_migration_database_url() -> str:
    """Load MIGRATION_DATABASE_URL securely from backend/.env without logging secrets."""
    url = get_migration_database_url()
    if has_placeholder_password(url):
        raise RuntimeError(
            "backend/.env MIGRATION_DATABASE_URL still contains a placeholder password. "
            "Configure the thirdeye_migrator password before running online Alembic commands."
        )
    return url


def _get_offline_dialect_url() -> str:
    """Return MIGRATION_DATABASE_URL or a credential-free dialect URL for --sql rendering."""
    try:
        return get_migration_database_url()
    except RuntimeError:
        return "postgresql+psycopg://localhost:5432/thirdeye_db"


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without opening a DBAPI connection."""
    url = _get_offline_dialect_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using MIGRATION_DATABASE_URL."""
    url = _get_migration_database_url()
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
