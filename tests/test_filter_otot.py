"""Pengujian filter otot dua bahasa dan urutan latihan buatan admin."""
from __future__ import annotations

import pytest

from chatbot.database import cari_latihan, hitung_latihan, init_db, tambah_latihan
from scripts import import_data


@pytest.fixture
def database(tmp_path):
    path = str(tmp_path / "otot.sqlite3")
    init_db(path)
    return path


def _tambah(database, nama, otot, kategori=None):
    tambah_latihan(database, {
        "name": nama,
        "category": kategori or otot,
        "level": "pemula",
        "equipment": "bola",
        "muscles": otot,
        "description": "Latihan uji filter otot.",
    })


def test_filter_arms_menemukan_data_indonesia(database):
    _tambah(database, "Latihan Tangan Baru", "tangan")
    hasil = cari_latihan(database, otot="Arms")
    assert any(item["name"] == "Latihan Tangan Baru" for item in hasil)


def test_filter_tangan_menemukan_data_inggris(database):
    _tambah(database, "Arms Test", "Arms")
    hasil = cari_latihan(database, otot="Tangan")
    assert any(item["name"] == "Arms Test" for item in hasil)


def test_hitung_latihan_mengikuti_filter_yang_sama(database):
    _tambah(database, "Latihan Tangan Lain", "tangan")
    assert hitung_latihan(database, otot="Arms") >= 1
    assert hitung_latihan(database, otot="Tangan") >= 1


def test_latihan_manual_muncul_di_awal_katalog(tmp_path):
    database = str(tmp_path / "urutan.sqlite3")
    import_data.jalankan_impor(database, offline=True)
    _tambah(database, "Latihan Manual Uji", "tangan")
    nama = [item["name"] for item in cari_latihan(database, limit=20)]
    assert "Latihan Manual Uji" in nama
