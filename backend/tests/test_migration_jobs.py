import os
import sqlite3
from concurrent.futures import Executor, Future
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.local_object_storage import LocalObjectStorage
from app.background_jobs import BackgroundJobManager, JobNotFoundError
from app.domain.identity import UserAccount
from app.migration_bundle import MigrationBundleVerifier
from app.transport.job_http import create_job_router
from app.workflows.migration_job_workflow import MigrationJobWorkflow


class InlineExecutor(Executor):
    def submit(self, fn, /, *args, **kwargs):
        future = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as error:
            future.set_exception(error)
        return future

    def shutdown(self, wait=True, *, cancel_futures=False) -> None:
        pass


class FixedIdentityHttp:
    def __init__(self, user: UserAccount) -> None:
        self._user = user

    def current_user(self) -> UserAccount:
        return self._user


def create_domain_database(path: Path) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE projects (id TEXT PRIMARY KEY)")
        connection.execute("INSERT INTO projects VALUES ('project-1')")
        connection.commit()


def build_workflow(tmp_path: Path, user: UserAccount):
    database_path = tmp_path / "domain.sqlite"
    create_domain_database(database_path)
    documents = LocalObjectStorage(tmp_path / "documents")
    datasets = LocalObjectStorage(tmp_path / "datasets")
    documents.write("project/paper.pdf", b"%PDF-1.7\nfixture")
    datasets.write("project/study.csv", b"participant,outcome\n1,4\n")
    manager = BackgroundJobManager(executor=InlineExecutor())
    workflow = MigrationJobWorkflow(
        manager,
        domain_database_path=database_path,
        checkpoint_database_path=tmp_path / "missing-checkpoints.sqlite",
        document_storage=documents,
        dataset_storage=datasets,
        export_root=tmp_path / "exports",
    )
    app = FastAPI()
    app.include_router(
        create_job_router(workflow, FixedIdentityHttp(user)),
        prefix="/api",
    )
    return TestClient(app), workflow, manager


def test_admin_creates_observes_and_downloads_migration_job(tmp_path: Path) -> None:
    admin = UserAccount(email="admin@example.com", is_admin=True)
    client, _, manager = build_workflow(tmp_path, admin)

    created = client.post("/api/jobs/migration-bundles")

    assert created.status_code == 202
    submitted = created.json()
    assert submitted["status"] == "queued"
    fetched = client.get(f"/api/jobs/{submitted['id']}")
    assert fetched.status_code == 200
    job = fetched.json()
    assert job["status"] == "succeeded"
    assert [event["progress"] for event in job["events"]] == [
        0,
        1,
        5,
        35,
        55,
        75,
        85,
        95,
        100,
    ]
    assert job["result"]["files"] == 3
    listed = client.get("/api/jobs")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [job["id"]]

    downloaded = client.get(f"/api/jobs/{job['id']}/result")
    assert downloaded.status_code == 200
    assert downloaded.headers["content-type"] == "application/zip"
    assert downloaded.headers["cache-control"] == "no-store"
    bundle_path = tmp_path / "downloaded.zip"
    bundle_path.write_bytes(downloaded.content)
    assert MigrationBundleVerifier().verify(bundle_path).valid is True
    manager.close()


def test_migration_jobs_require_admin_and_hide_other_owners(tmp_path: Path) -> None:
    admin = UserAccount(email="admin@example.com", is_admin=True)
    _, workflow, manager = build_workflow(tmp_path, admin)
    job = workflow.start(admin)
    member = UserAccount(email="member@example.com")
    member_root = tmp_path / "member"
    member_root.mkdir()
    member_client, _, member_manager = build_workflow(member_root, member)

    assert member_client.post("/api/jobs/migration-bundles").status_code == 403
    with pytest.raises(PermissionError, match="Administrator"):
        workflow.start(member)
    with pytest.raises(JobNotFoundError):
        workflow.get(job.id, member)
    assert workflow.list(member) == []
    manager.close()
    member_manager.close()


def test_failed_migration_job_exposes_error_but_has_no_download(tmp_path: Path) -> None:
    admin = UserAccount(email="admin@example.com", is_admin=True)
    manager = BackgroundJobManager(executor=InlineExecutor())
    workflow = MigrationJobWorkflow(
        manager,
        domain_database_path=tmp_path / "missing-domain.sqlite",
        checkpoint_database_path=tmp_path / "missing-checkpoints.sqlite",
        document_storage=LocalObjectStorage(tmp_path / "documents"),
        dataset_storage=LocalObjectStorage(tmp_path / "datasets"),
        export_root=tmp_path / "exports",
    )
    app = FastAPI()
    app.include_router(
        create_job_router(workflow, FixedIdentityHttp(admin)),
        prefix="/api",
    )
    client = TestClient(app)

    created = client.post("/api/jobs/migration-bundles")

    assert created.status_code == 202
    submitted = created.json()
    assert submitted["status"] == "queued"
    job = client.get(f"/api/jobs/{submitted['id']}").json()
    assert job["status"] == "failed"
    assert "Domain database does not exist" in job["error"]
    assert client.get(f"/api/jobs/{job['id']}/result").status_code == 409
    manager.close()


def test_postgres_mode_rejects_sqlite_migration_job(tmp_path: Path) -> None:
    admin = UserAccount(email="admin@example.com", is_admin=True)
    manager = BackgroundJobManager(executor=InlineExecutor())
    workflow = MigrationJobWorkflow(
        manager,
        domain_database_path=None,
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage=LocalObjectStorage(tmp_path / "documents"),
        dataset_storage=LocalObjectStorage(tmp_path / "datasets"),
        export_root=tmp_path / "exports",
    )
    app = FastAPI()
    app.include_router(
        create_job_router(workflow, FixedIdentityHttp(admin)),
        prefix="/api",
    )

    response = TestClient(app).post("/api/jobs/migration-bundles")

    assert response.status_code == 409
    assert "requires SQLite" in response.json()["detail"]
    manager.close()


def test_workflow_startup_removes_old_orphaned_result(tmp_path: Path) -> None:
    export_root = tmp_path / "exports"
    export_root.mkdir()
    orphan = export_root / (
        f"human-factors-migration-{uuid4()}-attempt-1.zip"
    )
    orphan.write_bytes(b"orphan")
    os.utime(orphan, (1, 1))
    manager = BackgroundJobManager(executor=InlineExecutor())

    MigrationJobWorkflow(
        manager,
        domain_database_path=tmp_path / "domain.sqlite",
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage=LocalObjectStorage(tmp_path / "documents"),
        dataset_storage=LocalObjectStorage(tmp_path / "datasets"),
        export_root=export_root,
    )

    assert not orphan.exists()
    manager.close()
