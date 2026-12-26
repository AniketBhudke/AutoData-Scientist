"""End-to-end tests for all 12 enterprise SaaS features."""
from app.core.totp import totp_code


def test_public_status_and_theme(client, analyst_headers):
    st = client.get("/api/status")
    assert st.status_code == 200 and st.json()["status"] in ("operational", "maintenance", "degraded")
    assert len(st.json()["components"]) == 4

    t = client.patch("/api/auth/theme", headers=analyst_headers, json={"theme": "dark"})
    assert t.status_code == 200 and t.json()["theme"] == "dark"
    me = client.get("/api/auth/me", headers=analyst_headers).json()
    assert me["theme_preference"] == "dark"


def test_totp_2fa_lifecycle(client):
    reg = client.post("/api/auth/register", json={"name": "TwoFA User", "email": "twofa@example.com", "password": "Password123"})
    assert reg.status_code == 201
    tok = client.post("/api/auth/login/user", json={"email": "twofa@example.com", "password": "Password123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}

    setup = client.post("/api/auth/2fa/setup", headers=h).json()
    secret = setup["secret"]
    assert "otpauth://" in setup["otpauth_uri"]

    # Wrong code rejected
    assert client.post("/api/auth/2fa/enable", headers=h, json={"code": "000000"}).status_code == 400

    # Valid code enables 2FA
    code = totp_code(secret)
    assert client.post("/api/auth/2fa/enable", headers=h, json={"code": code}).json()["enabled"] is True

    # Login without code fails, login with code succeeds
    assert client.post("/api/auth/login/user", json={"email": "twofa@example.com", "password": "Password123"}).status_code == 401
    login_ok = client.post("/api/auth/login/user", json={"email": "twofa@example.com", "password": "Password123", "totp_code": totp_code(secret)})
    assert login_ok.status_code == 200

    # Disable 2FA
    assert client.post("/api/auth/2fa/disable", headers=h, json={"code": totp_code(secret)}).json()["enabled"] is False


def test_notifications_pins_schedules_keys_invites(client, admin_headers, analyst_headers, sales):
    # Pin a chart
    pin = client.post("/api/pins", headers=analyst_headers, json={
        "dataset_id": sales["id"], "title": "Pinned Sales",
        "chart_spec": {"id": "trend", "type": "area", "title": "Pinned Sales", "x": "period", "series": ["value"], "data": [{"period": "2024-01", "value": 10}]},
    })
    assert pin.status_code == 201
    pins = client.get("/api/pins", headers=analyst_headers).json()
    assert any(p["id"] == pin.json()["id"] for p in pins)
    assert client.delete(f"/api/pins/{pin.json()['id']}", headers=analyst_headers).status_code == 200

    # Dashboard cross-filter options returned
    dash = client.get(f"/api/datasets/{sales['id']}/dashboard", headers=analyst_headers).json()
    assert "filter_options" in dash and dash["filtered"] is False
    filtered = client.get(f"/api/datasets/{sales['id']}/dashboard?date_from=2024-01-01&date_to=2024-06-30", headers=analyst_headers).json()
    assert filtered["filtered"] is True

    # Scheduled PDF report + Run now + triggers notification
    sched = client.post("/api/schedules", headers=analyst_headers, json={
        "dataset_id": sales["id"], "name": "Test PDF Schedule", "job_type": "report_pdf", "cadence": "weekly",
    })
    assert sched.status_code == 201
    sid = sched.json()["id"]
    run = client.post(f"/api/schedules/{sid}/run", headers=analyst_headers)
    assert run.status_code == 200 and run.json()["last_status"] == "success"
    assert client.patch(f"/api/schedules/{sid}/toggle", headers=analyst_headers).json()["is_active"] is False

    notifs = client.get("/api/notifications", headers=analyst_headers).json()
    assert notifs["unread_count"] >= 1
    assert client.post("/api/notifications/read-all", headers=analyst_headers).status_code == 200

    # Scoped API key create + revoke
    key = client.post("/api/keys", headers=analyst_headers, json={"name": "CI Key"})
    assert key.status_code == 201 and key.json()["api_key"].startswith("ip_")
    assert client.delete(f"/api/keys/{key.json()['id']}", headers=analyst_headers).status_code == 200

    # Workspace invite create + accept by target user
    invitee = client.post("/api/auth/register", json={"name": "Invited Guest", "email": "invited@example.com", "password": "Password123"})
    inv = client.post("/api/invites", headers=admin_headers, json={
        "workspace_id": sales["workspace_id"], "email": "invited@example.com", "role": "viewer",
    })
    assert inv.status_code == 201
    inv_tok = client.post("/api/auth/login/user", json={"email": "invited@example.com", "password": "Password123"}).json()["access_token"]
    inv_h = {"Authorization": f"Bearer {inv_tok}"}
    acc = client.post("/api/invites/accept", headers=inv_h, json={"token": inv.json()["invite_token"]})
    assert acc.status_code == 200 and acc.json()["role"] == "viewer"
    my_ws = client.get("/api/workspaces/mine", headers=inv_h).json()
    assert any(w["id"] == sales["workspace_id"] for w in my_ws)
    assert invitee.status_code == 201
