"""Pengujian pagination katalog latihan."""
from __future__ import annotations

import pytest

from app import create_app
from scripts import import_data


@pytest.fixture
def client(tmp_path):
    database = str(tmp_path / "katalog.sqlite3")
    import_data.jalankan_impor(database, offline=True)
    app = create_app(test_config={
        "TESTING": True,
        "ADMIN_KEY": "",
        "DATABASE": database,
    })
    return app.test_client()


def test_offset_mengembalikan_data_berbeda(client):
    awal = client.get("/api/latihan?limit=20&offset=0").get_json()
    lanjut = client.get("/api/latihan?limit=20&offset=20").get_json()

    assert awal["count"] == lanjut["count"]
    assert len(awal["latihan"]) == 20
    assert awal["latihan"][0]["id"] != lanjut["latihan"][0]["id"]
    assert awal["offset"] == 0
    assert lanjut["offset"] == 20


def test_total_mengikuti_filter(client):
    semua = client.get("/api/latihan?limit=5").get_json()
    pemula = client.get("/api/latihan?level=pemula&limit=5").get_json()

    assert semua["count"] > pemula["count"] > 0
    assert len(pemula["latihan"]) <= pemula["count"]


def test_offset_negatif_dibuat_nol(client):
    data = client.get("/api/latihan?limit=5&offset=-99").get_json()
    assert data["offset"] == 0
