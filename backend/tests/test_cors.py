"""The browser frontend runs on another origin (Vite dev server); check CORS for credentialed requests."""

FRONTEND = "http://localhost:5173"


def test_preflight_allows_frontend_with_csrf_header(client):
    r = client.options("/predict", headers={"Origin": FRONTEND, "Access-Control-Request-Method": "POST",
                                            "Access-Control-Request-Headers": "x-csrf-token"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == FRONTEND
    assert r.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in r.headers["access-control-allow-headers"].lower()


def test_unknown_origin_not_allowed(client):
    r = client.options("/predict", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_cookies_are_samesite_lax(client):
    r = client.get("/auth/csrf", headers={"Origin": FRONTEND})
    assert r.headers["access-control-allow-origin"] == FRONTEND
    assert "samesite=lax" in r.headers["set-cookie"].lower()
