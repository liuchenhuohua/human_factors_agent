import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager, ExitStack
from dataclasses import dataclass, field
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.sqlite import SqliteSaver

from app.config import Settings


PostgresSaverFactory = Callable[
    [str], AbstractContextManager[BaseCheckpointSaver]
]


@dataclass
class CheckpointRuntime:
    backend: Literal["sqlite", "postgresql"]
    saver: BaseCheckpointSaver
    _resources: ExitStack = field(repr=False)

    def close(self) -> None:
        self._resources.close()


def build_checkpoint_runtime(
    app_settings: Settings,
    postgres_factory: PostgresSaverFactory | None = None,
) -> CheckpointRuntime:
    resources = ExitStack()
    if app_settings.database_url is None:
        connection = sqlite3.connect(
            app_settings.checkpoint_database_path,
            check_same_thread=False,
        )
        resources.callback(connection.close)
        return CheckpointRuntime(
            backend="sqlite",
            saver=SqliteSaver(connection),
            _resources=resources,
        )

    factory = postgres_factory or PostgresSaver.from_conn_string
    connection_string = normalize_psycopg_connection_string(
        app_settings.database_url.get_secret_value()
    )
    try:
        saver = resources.enter_context(factory(connection_string))
        saver.setup()
    except Exception:
        resources.close()
        raise
    return CheckpointRuntime(
        backend="postgresql",
        saver=saver,
        _resources=resources,
    )


def normalize_psycopg_connection_string(database_url: str) -> str:
    if database_url.startswith("postgresql+psycopg://"):
        return database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    return database_url
