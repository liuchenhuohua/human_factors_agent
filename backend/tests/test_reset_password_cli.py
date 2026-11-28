from pathlib import Path

import pytest

from app.adapters.sqlite_identity_store import SQLiteIdentityStore
from app.cli.reset_password import main as reset_password_main
from app.config import Settings
from app.domain.identity import AuthCredentials
from app.workflows.identity_workflow import AuthenticationError, IdentityWorkflow


def test_reset_password_cli_changes_password_and_revokes_sessions(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "identity.db"
    workflow = IdentityWorkflow(SQLiteIdentityStore(database_path))
    old_credentials = AuthCredentials(
        email="Owner@Example.com",
        password="correct horse battery",
    )
    old_session = workflow.register(old_credentials)
    entered_passwords = iter(
        ["a new sufficiently long password", "a new sufficiently long password"]
    )

    exit_code = reset_password_main(
        ["owner@example.com"],
        password_reader=lambda _: next(entered_passwords),
        app_settings=Settings(database_path=database_path, database_url=None),
    )

    assert exit_code == 0
    with pytest.raises(AuthenticationError):
        workflow.login(old_credentials)
    replacement = AuthCredentials(
        email="owner@example.com",
        password="a new sufficiently long password",
    )
    assert workflow.login(replacement).user.id == old_session.user.id
    with pytest.raises(AuthenticationError):
        workflow.authenticate(old_session.access_token)
