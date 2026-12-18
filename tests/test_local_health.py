import requests


def test_gateway_healthz():
    response = requests.get("http://localhost:8080/healthz", timeout=5)
    assert response.status_code == 200
    assert response.json()["service"] == "gateway"


def test_frontend_health():
    response = requests.get("http://localhost:8080/", timeout=5)
    assert response.status_code == 200


def test_service_healths():
    for service in ("identity", "academic", "analytics"):
        response = requests.get(
            f"http://localhost:8080/healthz/{service}",
            timeout=5,
        )
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

