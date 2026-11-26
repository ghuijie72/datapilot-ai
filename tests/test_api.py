from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import monitor

client = TestClient(app)


def test_health_endpoint_reports_model_configuration():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "model_configured" in response.json()


def test_upload_and_preview_csv():
    response = client.post(
        "/api/upload",
        files={"file": ("sales.csv", b"channel,sales\nweb,12\napp,20\n", "text/csv")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["profile"]["rows"] == 2
    assert data["profile"]["columns"] == 2

    sample = client.get(f"/api/dataset/{data['dataset_id']}/sample?limit=1")
    assert sample.status_code == 200
    assert sample.json()["rows"] == [{"channel": "web", "sales": 12}]


def test_monitor_upload_and_filter():
    monitor.MONITOR_DF = None
    response = client.post(
        "/api/monitor/upload",
        files={
            "file": (
                "repurchase.csv",
                (
                    b"date,country,channel,first_orders,orders_2_in_7d,"
                    b"orders_3_in_7d,orders_3_in_15d\n"
                    b"2026-01-01,AU,web,10,4,2,3\n"
                    b"2026-01-02,US,app,20,8,4,6\n"
                ),
                "text/csv",
            )
        },
    )

    assert response.status_code == 200
    result = client.get("/api/monitor/repurchase?country=AU")
    assert result.status_code == 200
    assert result.json()["totals"]["first_orders"] == 10
    assert result.json()["totals"]["rate_2_in_7d"] == 40
