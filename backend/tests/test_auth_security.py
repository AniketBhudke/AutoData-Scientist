from tests.conftest import upload


def test_register_login_roles(client, admin_headers):
    r = client.post("/api/auth/register", json={"name": "Viv Viewer", "email": "viv@example.com", "password": "Password123"})
    assert r.status_code == 201 and r.json()["role"] == "analyst"  # only the first user is admin
    uid = r.json()["id"]
    assert client.patch(f"/api/admin/users/{uid}", headers=admin_headers, json={"role": "viewer"}).json()["role"] == "viewer"


def test_weak_password_and_duplicates(client, admin_headers):
    assert client.post("/api/auth/register", json={"name": "Weak", "email": "w@example.com", "password": "abcdefgh"}).status_code == 422
    assert client.post("/api/auth/register", json={"name": "Dup", "email": "admin@example.com", "password": "Password123"}).status_code == 409


def test_unauthenticated_and_bad_login(client):
    assert client.get("/api/datasets").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrongpass1"}).status_code == 401


def test_separate_admin_and_user_login(client):
    client.post("/api/auth/register", json={"name": "Role User", "email": "role@example.com", "password": "Password123"})
    assert client.post("/api/auth/login/user", json={"email": "role@example.com", "password": "Password123"}).status_code == 200
    assert client.post("/api/auth/login/admin", json={"email": "role@example.com", "password": "Password123"}).status_code == 403
    assert client.post("/api/auth/login/user", json={"email": "admin@example.com", "password": "Password123"}).status_code == 403
    assert client.post("/api/auth/login/admin", json={"email": "admin@example.com", "password": "Password123"}).status_code == 200


def test_admin_cannot_access_analytics(client, admin_headers, sales):
    assert client.get("/api/datasets", headers=admin_headers).status_code == 403
    assert client.get("/api/ml/models", headers=admin_headers).status_code == 403
    assert client.get("/api/dashboard", headers=admin_headers).status_code == 403


def test_admin_user_management_detail_and_revoke(client, admin_headers):
    created = client.post("/api/auth/register", json={
        "name": "Managed User",
        "email": "managed@example.com",
        "password": "Password123",
    })
    assert created.status_code == 201
    uid = created.json()["id"]
    token = client.post("/api/auth/login/user", json={
        "email": "managed@example.com",
        "password": "Password123",
    }).json()["access_token"]
    detail = client.get(f"/api/admin/users/{uid}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["profile"]["email"] == "managed@example.com"
    assert detail.json()["active_sessions"] >= 1
    assert client.get("/api/admin/users?search=Managed&role=analyst&status=active", headers=admin_headers).status_code == 200
    revoked = client.post(f"/api/admin/users/{uid}/sessions/revoke", headers=admin_headers)
    assert revoked.status_code == 200 and revoked.json()["revoked"] >= 1
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    permissions = client.get("/api/admin/permissions", headers=admin_headers)
    assert permissions.status_code == 200
    assert "models.approve" in permissions.json()["admin"]
    assert "datasets.read" not in permissions.json()["admin"]


def test_admin_workspace_management(client, admin_headers):
    created = client.post("/api/admin/workspaces", headers=admin_headers, json={
        "name": "Managed Workspace",
        "owner_email": "admin@example.com",
    })
    assert created.status_code == 201
    workspace_id = created.json()["id"]
    assert client.patch(f"/api/admin/workspaces/{workspace_id}", headers=admin_headers,
                        json={"status": "suspended"}).json()["status"] == "suspended"
    assert client.patch(f"/api/admin/workspaces/{workspace_id}", headers=admin_headers,
                        json={"status": "active"}).json()["status"] == "active"
    client.post("/api/auth/register", json={
        "name": "Workspace Member",
        "email": "workspace-member@example.com",
        "password": "Password123",
    })
    assert client.post(f"/api/admin/workspaces/{workspace_id}/members", headers=admin_headers,
                       json={"email": "workspace-member@example.com", "role": "viewer"}).status_code == 200
    members = client.get(f"/api/admin/workspaces/{workspace_id}/members", headers=admin_headers).json()
    member_id = next(m["user_id"] for m in members if m["email"] == "workspace-member@example.com")
    assert client.delete(f"/api/admin/workspaces/{workspace_id}/members/{member_id}",
                         headers=admin_headers).status_code == 200


def test_granular_permission_matrix(client, admin_headers, sales):
    client.post("/api/auth/register", json={"name": "Role Analyst", "email": "role-analyst@example.com", "password": "Password123"})
    analyst_token = client.post("/api/auth/login/user", json={"email": "role-analyst@example.com", "password": "Password123"}).json()["access_token"]
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}

    viewer = client.post("/api/auth/register", json={"name": "Role Viewer", "email": "role-viewer@example.com", "password": "Password123"})
    client.patch(f"/api/admin/users/{viewer.json()['id']}", headers=admin_headers, json={"role": "viewer"})
    viewer_token = client.post("/api/auth/login/user", json={"email": "role-viewer@example.com", "password": "Password123"}).json()["access_token"]
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    assert client.post("/api/ml/models/999/promote", headers=analyst_headers).status_code == 403
    assert client.post("/api/ml/predict", headers=viewer_headers, json={"model_id": 999, "records": []}).status_code == 403

    client.post(f"/api/admin/workspaces/{sales['workspace_id']}/members", headers=admin_headers,
                json={"email": "role-analyst@example.com", "role": "viewer"})
    assert client.post("/api/datasets/upload", headers=analyst_headers,
                       data={"workspace_id": str(sales["workspace_id"])},
                       files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 403


def test_forgot_password_reset(client, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ENV", "development")
    client.post("/api/auth/register", json={"name": "Reset User", "email": "reset@example.com", "password": "Password123"})
    response = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert response.status_code == 200
    token = response.json()["reset_token"]
    assert client.post("/api/auth/reset-password", json={"token": token, "password": "NewPassword456"}).status_code == 200
    assert client.post("/api/auth/login/user", json={"email": "reset@example.com", "password": "NewPassword456"}).status_code == 200


def test_logout_revokes_token(client):
    tok = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "Password123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/auth/me", headers=h).status_code == 200
    client.post("/api/auth/logout", headers=h)
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_viewer_is_read_only_and_isolated(client, admin_headers, sales):
    tok = client.post("/api/auth/login", json={"email": "viv@example.com", "password": "Password123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    # viewer cannot see admin's workspace datasets (404, not 403: no id probing) and cannot write
    assert client.get(f"/api/datasets/{sales['id']}", headers=h).status_code == 404
    assert client.post("/api/datasets/upload", headers=h, files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 403
    assert client.get("/api/datasets", headers=h).json() == []
    assert client.get("/api/admin/users", headers=h).status_code == 403
    # sharing the workspace gives read access but still no write
    client.post(f"/api/admin/workspaces/{sales['workspace_id']}/members", headers=admin_headers, json={"email": "viv@example.com"})
    assert client.get(f"/api/datasets/{sales['id']}", headers=h).status_code == 200
    assert client.post("/api/ml/train", headers=h, json={"dataset_id": sales["id"], "task": "regression", "target": "profit"}).status_code == 403


def test_upload_restrictions(client, analyst_headers):
    assert client.post("/api/datasets/upload", headers=analyst_headers, files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
    assert client.post("/api/datasets/upload", headers=analyst_headers, files={"file": ("e.csv", b"", "text/csv")}).status_code == 400


def test_ssrf_blocked_when_local_sources_disabled(client, analyst_headers, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ALLOW_LOCAL_SOURCES", False)
    r = client.post("/api/datasets/import/api", headers=analyst_headers, json={"url": "http://127.0.0.1:8000/api/health"})
    assert r.status_code == 400 and "blocked" in r.json()["detail"]
    r = client.post("/api/datasets/import/api", headers=analyst_headers, json={"url": "file:///etc/passwd"})
    assert r.status_code == 400
