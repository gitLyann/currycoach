"""Pengujian endpoint uji pola tambahan admin."""
from __future__ import annotations

import pytest

from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(test_config={
        "TESTING": True,
        "ADMIN_KEY": "",
        "DATABASE": str(tmp_path / "uji.sqlite3"),
    })
    return app.test_client()


def test_uji_pola_setelah_ditambahkan(client):
    tambah = client.post("/api/admin/pola", json={
        "tag": "teknik_dribble",
        "pattern": "coba pola unik xyz",
    })
    assert tambah.status_code == 201

    hasil = client.post("/api/admin/pola/uji", json={"kalimat": "coba pola unik xyz"})
    data = hasil.get_json()
    assert hasil.status_code == 200
    assert data["cocok"] is True
    assert data["intent"] == "teknik_dribble"
    assert data["score"] >= 0.45
    assert data["threshold"] >= 0
    assert isinstance(data["kandidat"], list)
    assert "reply" in data


def test_uji_kalimat_yang_belum_dikenali(client):
    hasil = client.post("/api/admin/pola/uji", json={"kalimat": "qwertyuiop"})
    data = hasil.get_json()
    assert hasil.status_code == 200
    assert data["cocok"] is False
    assert data["intent"] in {"fallback", "referensi", None}
    assert isinstance(data["kandidat"], list)


def test_uji_tidak_menyimpan_riwayat(client):
    sebelum = client.get("/api/history/currycoach").get_json()["count"]
    client.post("/api/admin/pola/uji", json={"kalimat": "apa itu dribble"})
    sesudah = client.get("/api/history/currycoach").get_json()["count"]
    assert sesudah == sebelum


def test_uji_pola_butuh_kalimat(client):
    hasil = client.post("/api/admin/pola/uji", json={})
    assert hasil.status_code == 400
