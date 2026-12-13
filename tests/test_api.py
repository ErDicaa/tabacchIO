from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.antispam import rate_limiter
from app.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limiter.reset()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_health_and_frontend_served(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["app"] == "tabacchIO"

    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "tabacchIO" in index_res.text


def test_create_filter_and_update_machine(client: TestClient):
    payload = {
        "osm_id": "node/123456789",
        "name": "Tabaccheria Test Duomo",
        "address": "Via Torino 10, Milano",
        "city": "Milano",
        "lat": 45.4631,
        "lng": 9.1882,
        "status": "WORKING",
        "accepts_card": False,
        "accepts_contactless": True,  # deve attivare automaticamente accepts_card=True
        "accepts_cash": True,
        "gives_change": True,
        "hours_mode": "H24",
        "reads_health_card": True,
        "reads_cie": True,
        "has_cigarettes": True,
        "has_iqos_terea": True,
        "has_vape": False,
        "has_rolling_tobacco": True,
        "has_services": False,
        "notes": "Test veloce",
    }

    create_res = client.post("/api/machines", json=payload)
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["accepts_card"] is True
    assert created["accepts_contactless"] is True
    assert created["confirmations_count"] == 1
    machine_id = created["id"]

    # Verifica filtri combinati
    list_res = client.get("/api/machines", params={"accepts_card": "true", "has_iqos_terea": "true", "hours_mode": "H24"})
    assert list_res.status_code == 200
    ids = [m["id"] for m in list_res.json()]
    assert machine_id in ids

    # Filtro che non matcha (has_vape=true)
    empty_res = client.get("/api/machines", params={"has_vape": "true"})
    assert empty_res.status_code == 200
    assert empty_res.json() == []

    # Aggiornamento scheda
    patch_res = client.patch(f"/api/machines/{machine_id}", json={"has_vape": True, "gives_change": False})
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["has_vape"] is True
    assert updated["gives_change"] is False


def test_waze_quick_reports_and_rate_limit(client: TestClient):
    create_res = client.post(
        "/api/machines",
        json={
            "name": "Tabacchi Stazione",
            "address": "Piazza Stazione 1, Firenze",
            "city": "Firenze",
            "lat": 43.7764,
            "lng": 11.2479,
            "accepts_card": True,
        },
    )
    machine_id = create_res.json()["id"]

    # 1° report: conferma OK
    r1 = client.post(f"/api/machines/{machine_id}/report", json={"report_type": "CONFIRM"})
    assert r1.status_code == 200
    assert r1.json()["confirmations_count"] == 2
    assert r1.json()["status"] == "WORKING"

    # 2° report: segnala POS guasto
    r2 = client.post(f"/api/machines/{machine_id}/report", json={"report_type": "POS_DOWN", "comment": "POS offline"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "POS_DOWN"
    assert len(r2.json()["reports"]) >= 3

    # 3° report immediato dallo stesso client -> bloccato da rate limiter (429)
    r3 = client.post(f"/api/machines/{machine_id}/report", json={"report_type": "OUT_OF_ORDER"})
    assert r3.status_code == 429


def test_honeypot_blocks_bots(client: TestClient):
    res = client.post(
        "/api/machines",
        json={
            "name": "Bot Tabacchi",
            "address": "Via Spam 1, Roma",
            "lat": 41.9,
            "lng": 12.5,
            "website": "https://spam.example.com",
        },
    )
    assert res.status_code == 400
