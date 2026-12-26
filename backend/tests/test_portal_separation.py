"""Tests for complete Admin/User portal separation, governance, health, settings & user features."""


def test_admin_governance_workflow_and_audit_export(client, admin_headers, analyst_headers, churn):
    # Train a model as Analyst
    trained = client.post(
        "/api/ml/train",
        headers=analyst_headers,
        json={"dataset_id": churn["id"], "task": "auto", "target": "churn", "tune": False},
    )
    assert trained.status_code == 201, trained.text
    model_id = trained.json()["model"]["id"]
    exp_id = trained.json()["experiment"]["id"]

    # Analyst cannot approve directly
    assert client.post(f"/api/ml/models/{model_id}/promote", headers=analyst_headers).status_code == 403

    # Analyst submits deployment approval request
    req = client.post(
        f"/api/ml/models/{model_id}/request-approval",
        headers=analyst_headers,
        json={"notes": "Ready for production review"},
    )
    assert req.status_code == 201, req.text
    req_id = req.json()["id"]

    # Duplicate pending request blocked
    assert client.post(
        f"/api/ml/models/{model_id}/request-approval",
        headers=analyst_headers,
        json={"notes": "Duplicate"},
    ).status_code == 409

    # Analyst cannot hit admin governance endpoints
    assert client.get("/api/admin/models", headers=analyst_headers).status_code == 403
    assert client.get("/api/admin/deployment-requests", headers=analyst_headers).status_code == 403

    # Admin inspects inventory & approves deployment request
    inv = client.get("/api/admin/models", headers=admin_headers)
    assert inv.status_code == 200 and any(m["id"] == model_id for m in inv.json())
    reqs = client.get("/api/admin/deployment-requests?status=pending", headers=admin_headers)
    assert reqs.status_code == 200 and any(r["id"] == req_id for r in reqs.json())

    approved = client.post(
        f"/api/admin/deployment-requests/{req_id}/approve",
        headers=admin_headers,
        json={"comment": "Metrics verified"},
    )
    assert approved.status_code == 200 and approved.json()["stage"] == "production"

    # Approval history & audit export
    hist = client.get("/api/admin/approval-history", headers=admin_headers)
    assert hist.status_code == 200 and any(h["action"] == "ml.approve_deployment" for h in hist.json())

    csv_export = client.get("/api/admin/audit-logs/export?format=csv", headers=admin_headers)
    assert csv_export.status_code == 200 and "ml.approve_deployment" in csv_export.text
    json_export = client.get("/api/admin/audit-logs/export?format=json&action=ml.approve_deployment", headers=admin_headers)
    assert json_export.status_code == 200 and len(json_export.json()) >= 1

    # Experiment comparison endpoint
    cmp_res = client.post("/api/ml/experiments/compare", headers=analyst_headers, json=[exp_id])
    assert cmp_res.status_code == 200 and cmp_res.json()[0]["id"] == exp_id


def test_admin_health_settings_and_maintenance(client, admin_headers, analyst_headers):
    health = client.get("/api/admin/health", headers=admin_headers)
    assert health.status_code == 200
    body = health.json()
    assert body["database"]["connected"] is True
    assert isinstance(body["database"]["latency_ms"], float)
    assert "avg_latency_ms" in body["api"] and "p95_latency_ms" in body["api"]
    assert body["storage"]["total_bytes"] >= 0

    # Non-admin denied
    assert client.get("/api/admin/health", headers=analyst_headers).status_code == 403
    assert client.get("/api/admin/settings", headers=analyst_headers).status_code == 403

    # Admin updates settings and enables maintenance mode
    updated = client.patch(
        "/api/admin/settings",
        headers=admin_headers,
        json={"settings": {"max_upload_mb": 42, "maintenance_mode": True}},
    )
    assert updated.status_code == 200
    assert updated.json()["max_upload_mb"]["value"] == 42

    # User analytics endpoints blocked during maintenance while admin/health remain open
    assert client.get("/api/datasets", headers=analyst_headers).status_code == 503
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/admin/health", headers=admin_headers).status_code == 200

    # Restore maintenance mode OFF
    client.patch("/api/admin/settings", headers=admin_headers, json={"settings": {"maintenance_mode": False}})
    assert client.get("/api/datasets", headers=analyst_headers).status_code == 200


def test_controlled_user_deletion_and_profile(client, admin_headers, analyst_headers):
    # Create disposable user and delete cleanly
    reg = client.post("/api/auth/register", json={"name": "Temp User", "email": "tempdel@example.com", "password": "Password123"})
    assert reg.status_code == 201
    uid = reg.json()["id"]
    assert client.delete(f"/api/admin/users/{uid}", headers=admin_headers).status_code == 200

    # Admin cannot delete self
    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert client.delete(f"/api/admin/users/{me['id']}", headers=admin_headers).status_code == 400

    # Profile update & session listing
    updated = client.patch("/api/auth/me", headers=analyst_headers, json={"name": "Updated Analyst"})
    assert updated.status_code == 200 and updated.json()["name"] == "Updated Analyst"
    sessions = client.get("/api/auth/sessions", headers=analyst_headers)
    assert sessions.status_code == 200 and any(s["is_current"] for s in sessions.json())


def test_cleaning_suggestions_and_viewer_readonly(client, admin_headers, analyst_headers, sales):
    # Automated cleaning suggestions
    sugg = client.get(f"/api/datasets/{sales['id']}/cleaning-suggestions", headers=analyst_headers)
    assert sugg.status_code == 200 and "suggestions" in sugg.json()

    # Dashboard summary
    dash = client.get("/api/dashboard", headers=analyst_headers)
    assert dash.status_code == 200 and dash.json()["summary"]["total_records"] > 0

    # Viewer role strictly read-only & denied admin
    v = client.post("/api/auth/register", json={"name": "Read Viewer", "email": "rviewer@example.com", "password": "Password123"})
    client.patch(f"/api/admin/users/{v.json()['id']}", headers=admin_headers, json={"role": "viewer"})
    vt = client.post("/api/auth/login/user", json={"email": "rviewer@example.com", "password": "Password123"}).json()["access_token"]
    vh = {"Authorization": f"Bearer {vt}"}
    assert client.get("/api/admin/stats", headers=vh).status_code == 403
    assert client.get("/api/admin/users", headers=vh).status_code == 403
    assert client.post("/api/datasets/upload", headers=vh, files={"file": ("v.csv", b"a,b\n1,2\n", "text/csv")}).status_code == 403
    assert client.get("/api/dashboard", headers=vh).status_code == 200


def test_dataset_version_compare(client, analyst_headers, sales):
    versions = client.get(f"/api/datasets/{sales['id']}/versions", headers=analyst_headers).json()
    if len(versions) >= 2:
        v1, v2 = versions[-1]["id"], versions[0]["id"]
        res = client.get(f"/api/datasets/{sales['id']}/versions/compare?v1={v1}&v2={v2}", headers=analyst_headers)
        assert res.status_code == 200 and "row_delta" in res.json()
