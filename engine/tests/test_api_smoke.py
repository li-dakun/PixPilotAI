"""api 冒烟：health/albums 路由可用且形状正确。"""

from __future__ import annotations


def test_health_ok(app_client):
    r = app_client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "exts" in body and isinstance(body["exts"], list)


def test_albums_empty_on_fresh_db(app_client):
    r = app_client.get("/albums")
    assert r.status_code == 200
    assert r.json() == {"albums": []}
