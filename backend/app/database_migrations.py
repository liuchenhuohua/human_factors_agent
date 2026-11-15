from pathlib import Path
from threading import Lock

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool


class DatabaseMigrationError(RuntimeError):
    pass


class DatabaseMigrationManager:
    def __init__(self, database_url: str) -> None:
        self._database_url = normalize_sqlalchemy_database_url(database_url)

    def upgrade(self, revision: str = "head") -> None:
        config = Config(str(_alembic_config_path()))
        config.set_main_option("script_location", str(_migration_script_path()))
        config.set_main_option("sqlalchemy.url", self._database_url)
        config.attributes["database_url_override"] = True
        try:
            command.upgrade(config, revision)
        except Exception as error:
            raise DatabaseMigrationError(
                f"Failed to migrate the project database to {revision}"
            ) from error

    def current_revision(self) -> str | None:
        engine = create_engine(self._database_url, poolclass=NullPool)
        try:
            with engine.connect() as connection:
                return MigrationContext.configure(connection).get_current_revision()
        finally:
            engine.dispose()


_upgrade_lock = Lock()
_upgraded_database_urls: set[str] = set()


def sqlite_database_url(database_path: Path) -> str:
    resolved = database_path.expanduser().resolve()
    return f"sqlite:///{resolved.as_posix()}"


def normalize_sqlalchemy_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def ensure_sqlite_database_schema(database_path: Path) -> None:
    resolved = database_path.expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    database_url = sqlite_database_url(resolved)
    with _upgrade_lock:
        if database_url in _upgraded_database_urls and resolved.exists():
            return
        DatabaseMigrationManager(database_url).upgrade()
        _upgraded_database_urls.add(database_url)


def _alembic_config_path() -> Path:
    return Path(__file__).resolve().parents[1] / "alembic.ini"


def _migration_script_path() -> Path:
    return Path(__file__).resolve().parents[1] / "migrations"
