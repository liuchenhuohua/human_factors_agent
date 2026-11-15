from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def auth(token: str, etag: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if etag is not None:
        headers["If-Match"] = etag
    return headers


def test_stale_project_write_is_rejected_with_current_etag(tmp_path: Path) -> None:
    settings = Settings(
        database_path=tmp_path / "concurrency.db",
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage_path=tmp_path / "documents",
        dataset_storage_path=tmp_path / "datasets",
    )
    with TestClient(create_app(settings)) as client:
        registered = client.post(
            "/api/auth/register",
            json={
                "email": "concurrency@example.com",
                "password": "a safe concurrency password",
            },
        )
        token = registered.json()["access_token"]
        created = client.post(
            "/api/projects",
            headers=auth(token),
            json={
                "name": "并发控制研究",
                "pain_point": "多个窗口同时编辑可能覆盖已经完成的专业审批结果",
                "population": "人因工程师",
                "context": "多窗口研究工作台",
                "constraints": [],
            },
        )
        assert created.status_code == 201, created.text
        project = created.json()
        project_id = project["id"]

        loaded = client.get(
            f"/api/projects/{project_id}/workspace",
            headers=auth(token),
        )
        original_etag = loaded.headers["etag"]
        assert original_etag.startswith('"hfa-')

        answers = {
            question["id"]: "用于验证乐观并发控制的完整专业回答"
            for question in project["clarification_questions"]
        }
        missing_precondition = client.post(
            f"/api/projects/{project_id}/clarifications",
            headers=auth(token),
            json={"answers": answers},
        )
        assert missing_precondition.status_code == 428
        assert missing_precondition.headers["etag"] == original_etag

        updated = client.post(
            f"/api/projects/{project_id}/clarifications",
            headers=auth(token, original_etag),
            json={"answers": answers},
        )
        assert updated.status_code == 200
        current_etag = updated.headers["etag"]
        assert current_etag != original_etag

        stale = client.post(
            f"/api/projects/{project_id}/problem-frame/approve",
            headers=auth(token, original_etag),
        )
        assert stale.status_code == 412
        assert stale.headers["etag"] == current_etag

        approved = client.post(
            f"/api/projects/{project_id}/problem-frame/approve",
            headers=auth(token, current_etag),
        )
        assert approved.status_code == 200
        assert approved.headers["etag"] != current_etag


def test_simultaneous_writes_with_one_etag_have_one_winner(tmp_path: Path) -> None:
    settings = Settings(
        database_path=tmp_path / "simultaneous.db",
        checkpoint_database_path=tmp_path / "checkpoints.sqlite",
        document_storage_path=tmp_path / "documents",
        dataset_storage_path=tmp_path / "datasets",
    )
    with TestClient(create_app(settings)) as client:
        token = client.post(
            "/api/auth/register",
            json={
                "email": "parallel@example.com",
                "password": "a parallel request password",
            },
        ).json()["access_token"]
        project = client.post(
            "/api/projects",
            headers=auth(token),
            json={
                "name": "同时写入研究",
                "pain_point": "两个请求同时保存同一研究项目可能导致静默覆盖",
                "population": "研究人员",
                "context": "多窗口审批场景",
                "constraints": [],
            },
        ).json()
        project_id = project["id"]
        etag = client.get(
            f"/api/projects/{project_id}/workspace",
            headers=auth(token),
        ).headers["etag"]
        answers = {
            question["id"]: "用于同时请求测试的完整澄清回答"
            for question in project["clarification_questions"]
        }

        def submit_clarifications():
            return client.post(
                f"/api/projects/{project_id}/clarifications",
                headers=auth(token, etag),
                json={"answers": answers},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: submit_clarifications(), range(2)))

        assert sorted(response.status_code for response in responses) == [200, 412]
