import sqlite3
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.problem_framer import RuleBasedProblemFramer
from app.adapters.sqlite_identity_store import SQLiteIdentityStore
from app.adapters.sqlite_project_store import SQLiteProjectStore
from app.domain.project import ProjectIntake
from app.transport.http import create_router
from app.transport.identity_http import IdentityHttp, create_identity_router
from app.workflows.identity_workflow import IdentityWorkflow
from app.workflows.project_workflow import ProjectWorkflow


def build_access_app(tmp_path: Path):
    database_path = tmp_path / "identity.db"
    projects = ProjectWorkflow(
        RuleBasedProblemFramer(),
        SQLiteProjectStore(database_path),
    )
    identity = IdentityWorkflow(SQLiteIdentityStore(database_path), session_hours=1)
    identity_http = IdentityHttp(identity)
    app = FastAPI()
    app.include_router(
        create_identity_router(identity, identity_http, projects),
        prefix="/api",
    )
    app.include_router(
        create_router(projects, identity, identity_http),
        prefix="/api",
    )
    return TestClient(app), projects, database_path


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def project_payload(name: str) -> dict:
    return {
        "name": name,
        "pain_point": "复杂界面导致操作员认知负荷升高且容易出错",
        "population": "控制室操作员",
        "context": "日常监控与告警处置任务",
        "constraints": [],
    }


def test_accounts_sessions_and_project_isolation(tmp_path: Path) -> None:
    client, _, database_path = build_access_app(tmp_path)
    owner = client.post(
        "/api/auth/register",
        json={"email": "Owner@Example.com", "password": "correct horse battery"},
    )
    assert owner.status_code == 201
    owner_session = owner.json()
    assert owner_session["user"]["email"] == "owner@example.com"
    assert owner_session["user"]["is_admin"] is True

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/projects").status_code == 401
    created = client.post(
        "/api/projects",
        headers=auth(owner_session["access_token"]),
        json=project_payload("所有者项目"),
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    collaborator = client.post(
        "/api/auth/register",
        json={"email": "member@example.com", "password": "another secure password"},
    ).json()
    assert collaborator["user"]["is_admin"] is False
    assert client.get(
        "/api/projects",
        headers=auth(collaborator["access_token"]),
    ).json() == []
    forbidden = client.get(
        f"/api/projects/{project_id}",
        headers=auth(collaborator["access_token"]),
    )
    assert forbidden.status_code == 403
    assert client.get(
        f"/api/projects/{project_id}",
        headers=auth(owner_session["access_token"]),
    ).status_code == 200

    with sqlite3.connect(database_path) as connection:
        password_digest = connection.execute(
            "SELECT password_digest FROM user_accounts WHERE email = ?",
            ("owner@example.com",),
        ).fetchone()[0]
        stored_token = connection.execute(
            "SELECT token_digest FROM auth_sessions WHERE user_id = ?",
            (owner_session["user"]["id"],),
        ).fetchone()[0]
    assert "correct horse battery" not in password_digest
    assert owner_session["access_token"] != stored_token

    logged_out = client.post(
        "/api/auth/logout",
        headers=auth(owner_session["access_token"]),
    )
    assert logged_out.status_code == 204
    assert client.get(
        "/api/auth/session",
        headers=auth(owner_session["access_token"]),
    ).status_code == 401


def test_first_account_claims_unowned_legacy_projects(tmp_path: Path) -> None:
    client, projects, _ = build_access_app(tmp_path)
    legacy = projects.start(ProjectIntake.model_validate(project_payload("历史项目")))

    registered = client.post(
        "/api/auth/register",
        json={"email": "first@example.com", "password": "a sufficiently long password"},
    )
    token = registered.json()["access_token"]
    listed = client.get("/api/projects", headers=auth(token))

    assert listed.status_code == 200
    assert [project["id"] for project in listed.json()] == [str(legacy.id)]


def test_login_rejects_bad_credentials_and_duplicate_email(tmp_path: Path) -> None:
    client, _, _ = build_access_app(tmp_path)
    credentials = {
        "email": "researcher@example.com",
        "password": "a secure research password",
    }
    assert client.post("/api/auth/register", json=credentials).status_code == 201
    assert client.post("/api/auth/register", json=credentials).status_code == 409
    assert client.post(
        "/api/auth/login",
        json={**credentials, "password": "wrong password value"},
    ).status_code == 401
    assert client.post("/api/auth/login", json=credentials).status_code == 200


def test_complete_application_protects_research_routes(tmp_path: Path) -> None:
    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        database_path=tmp_path / "app.db",
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage_path=tmp_path / "documents",
        dataset_storage_path=tmp_path / "datasets",
        migration_export_path=tmp_path / "migrations",
    )
    credentials = {
        "email": "full-app@example.com",
        "password": "full application password",
    }
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/workspaces").status_code == 401
        assert client.post("/api/jobs/migration-bundles").status_code == 401
        registered = client.post(
            "/api/auth/register",
            json=credentials,
        )
        token = registered.json()["access_token"]
        assert client.get("/api/workspaces", headers=auth(token)).status_code == 200
        assert client.get("/api/projects", headers=auth(token)).status_code == 200
        created_job = client.post(
            "/api/jobs/migration-bundles",
            headers=auth(token),
        )
        assert created_job.status_code == 202
        job_id = created_job.json()["id"]
        for _ in range(100):
            job = client.get(f"/api/jobs/{job_id}", headers=auth(token)).json()
            if job["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.01)
        assert job["status"] == "succeeded"
        assert client.get(
            f"/api/jobs/{job_id}/result",
            headers=auth(token),
        ).status_code == 200

    with TestClient(create_app(settings)) as restarted:
        login = restarted.post("/api/auth/login", json=credentials)
        restarted_token = login.json()["access_token"]
        jobs = restarted.get(
            "/api/jobs",
            headers=auth(restarted_token),
        ).json()
        assert [(job["id"], job["status"]) for job in jobs] == [
            (job_id, "succeeded")
        ]
        assert restarted.get(
            f"/api/jobs/{job_id}/result",
            headers=auth(restarted_token),
        ).status_code == 200


def test_both_local_frontend_addresses_can_reach_the_api(tmp_path: Path) -> None:
    from app.config import Settings
    from app.main import create_app

    settings = Settings(
        database_path=tmp_path / "cors.db",
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage_path=tmp_path / "documents",
        dataset_storage_path=tmp_path / "datasets",
        migration_export_path=tmp_path / "migrations",
    )
    with TestClient(create_app(settings)) as client:
        for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
            response = client.options(
                "/api/auth/login",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )

            assert response.status_code == 200
            assert response.headers["access-control-allow-origin"] == origin
