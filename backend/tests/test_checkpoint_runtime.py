from contextlib import contextmanager
from pathlib import Path

from app.checkpoint_runtime import (
    build_checkpoint_runtime,
    normalize_psycopg_connection_string,
)
from app.config import Settings


class FakePostgresSaver:
    def __init__(self) -> None:
        self.setup_called = False

    def setup(self) -> None:
        self.setup_called = True


def test_checkpoint_runtime_defaults_to_sqlite(tmp_path: Path) -> None:
    runtime = build_checkpoint_runtime(
        Settings(checkpoint_database_path=tmp_path / "checkpoints.sqlite")
    )
    try:
        assert runtime.backend == "sqlite"
        assert runtime.saver.__class__.__name__ == "SqliteSaver"
    finally:
        runtime.close()


def test_checkpoint_runtime_uses_and_closes_postgres_factory() -> None:
    saver = FakePostgresSaver()
    observed = {"url": None, "closed": False}

    @contextmanager
    def factory(database_url: str):
        observed["url"] = database_url
        try:
            yield saver
        finally:
            observed["closed"] = True

    runtime = build_checkpoint_runtime(
        Settings(
            database_url="postgresql+psycopg://user:password@localhost/hfa"
        ),
        postgres_factory=factory,
    )

    assert runtime.backend == "postgresql"
    assert runtime.saver is saver
    assert saver.setup_called is True
    assert observed["url"] == "postgresql://user:password@localhost/hfa"
    runtime.close()
    assert observed["closed"] is True


def test_psycopg_connection_string_normalization() -> None:
    assert normalize_psycopg_connection_string(
        "postgresql+psycopg://user:password@localhost/hfa"
    ) == "postgresql://user:password@localhost/hfa"
    assert normalize_psycopg_connection_string(
        "postgresql://user:password@localhost/hfa"
    ) == "postgresql://user:password@localhost/hfa"
