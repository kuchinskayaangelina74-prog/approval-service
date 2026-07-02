import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app, get_db
from app.models import Base, ApprovalStatus

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(name="db_session")
def fixture_db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(name="client")
def fixture_client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_and_ready(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_create_approval_request_success(client):
    headers = {
        "X-Workspace-Id": "workspace_123",
        "X-User-Id": "user_admin",
        "X-User-Permissions": "approval.create",
    }
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_001",
        "title": "Новый пост в блог",
        "description": "Тестовое описание",
        "reviewerUserIds": ["reviewer_1", "reviewer_2"],
    }
    response = client.post(
        "/api/v1/workspaces/workspace_123/approval-requests",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "pending"
    assert data["title"] == "Новый пост в блог"
    assert data["workspace_id"] == "workspace_123"


def test_create_approval_request_forbidden(client):
    headers = {
        "X-Workspace-Id": "workspace_123",
        "X-User-Id": "user_guest",
        "X-User-Permissions": "approval.read",  
    }
    payload = {
        "sourceType": "publication",
        "sourceId": "pub_001",
        "title": "Без прав",
        "reviewerUserIds": ["reviewer_1"],
    }
    response = client.post(
        "/api/v1/workspaces/workspace_123/approval-requests",
        json=payload,
        headers=headers,
    )
    assert response.status_code == 403


def test_workspace_isolation(client):
    headers = {
        "X-Workspace-Id": "workspace_A",
        "X-User-Id": "user_A",
        "X-User-Permissions": "approval.read",
    }

    response = client.get(
        "/api/v1/workspaces/workspace_B/approval-requests", headers=headers
    )
    assert response.status_code == 403
    assert "Workspace mismatch" in response.json()["detail"]


def test_idempotency_key(client):
    headers = {
        "X-Workspace-Id": "workspace_123",
        "X-User-Id": "user_admin",
        "X-User-Permissions": "approval.create",
        "X-Idempotency-Key": "unique-key-111",
    }
    payload = {
        "sourceType": "scenario",
        "sourceId": "sc_99",
        "title": "Сценарий видео",
        "reviewerUserIds": ["reviewer_1"],
    }

    resp1 = client.post(
        "/api/v1/workspaces/workspace_123/approval-requests",
        json=payload,
        headers=headers,
    )
    assert resp1.status_code == 201
    id1 = resp1.json()["id"]

    resp2 = client.post(
        "/api/v1/workspaces/workspace_123/approval-requests",
        json=payload,
        headers=headers,
    )
    assert resp2.status_code == 201
    assert resp2.json()["id"] == id1 


def test_final_state_machine_logic(client):
    headers_create = {
        "X-Workspace-Id": "workspace_123",
        "X-User-Id": "creator_1",
        "X-User-Permissions": "approval.create",
    }
    payload = {
        "sourceType": "edit",
        "sourceId": "edit_5",
        "title": "Правка текста",
        "reviewerUserIds": ["reviewer_boss"],
    }
    created_req = client.post(
        "/api/v1/workspaces/workspace_123/approval-requests",
        json=payload,
        headers=headers_create,
    ).json()
    req_id = created_req["id"]

    headers_review = {
        "X-Workspace-Id": "workspace_123",
        "X-User-Id": "reviewer_boss",
        "X-User-Permissions": "approval.decide",
    }
    approve_resp = client.post(
        f"/api/v1/workspaces/workspace_123/approval-requests/{req_id}/approve",
        headers=headers_review,
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"

    reject_resp = client.post(
        f"/api/v1/workspaces/workspace_123/approval-requests/{req_id}/reject",
        json={"reason": "Передумал"},
        headers=headers_review,
    )
    assert reject_resp.status_code == 400
    assert "Cannot change status of a finalized request" in reject_resp.json()["detail"]
