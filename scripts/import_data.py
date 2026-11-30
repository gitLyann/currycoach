"""Impor hasil scraping dan latihan dari API wger ke SQLite."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import requests
from bs4 import BeautifulSoup

from chatbot.galat import SumberDataError
from chatbot.database import init_db, simpan_latihan, simpan_referensi
from config import DATABASE, REFERENCE_DIR, USER_AGENT, WGER_API_URL

LATIHAN_BASKET = ROOT / "data" / "latihan_basket.json"
SNAPSHOT = REFERENCE_DIR.parent / "exercises_wger.json"


def muat_referensi(directory: Path = REFERENCE_DIR) -> list[dict]:
    """Kumpulkan paragraf dari berkas JSON hasil scraping."""
    records = []
    for path in sorted(Path(directory).glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for paragraph in data.get("paragraphs", []):
            if paragraph.strip():
                records.append({
                    "source_url": data.get("source_url", ""),
                    "domain": data.get("domain", ""),
                    "title": data.get("title", ""),
                    "paragraph": paragraph,
                    "extracted_at": data.get("extracted_at", ""),
                })
    return records


def normalisasi_latihan(item: dict) -> dict:
    """Ubah satu hasil API wger menjadi baris katalog latihan."""
    terjemahan = item.get("translations") or []
    pilihan = next(
        (t for t in terjemahan if t.get("language") == 2),
        terjemahan[0] if terjemahan else {},
    )
    name = str(item.get("name") or pilihan.get("name") or "").strip()
    kategori = str((item.get("category") or {}).get("name") or "")
    alat = ", ".join(
        str(equipment.get("name") or "") for equipment in item.get("equipment") or []
    ).strip(", ")
    otot = ", ".join(
        str(muscle.get("name_en") or muscle.get("name") or "")
        for muscle in item.get("muscles") or []
    ).strip(", ")
    deskripsi = BeautifulSoup(
        str(pilihan.get("description") or item.get("description") or ""),
        "html.parser",
    ).get_text(" ", strip=True)
    nama_rendah = name.lower()
    if not alat:
        level = "pemula"
    elif any(kata in nama_rendah for kata in ("advanced", "plyometric", "burpee")):
        level = "lanjutan"
    else:
        level = "menengah"
    return {
        "external_id": item.get("id"),
        "name": name,
        "category": kategori,
        "equipment": alat or "tanpa alat",
        "muscles": otot,
        "level": level,
        "description": deskripsi[:500],
        "source": "wger",
    }


def iter_wger(limit: int = 150, timeout: int = 30):
    """Generator: ambil latihan dari API wger halaman demi halaman memakai yield.

    Latihan dikirim satu per satu begitu halaman diterima, tanpa menunggu semua halaman
    selesai (hemat memori), dan berhenti tepat saat `limit` tercapai.
    """
    batas = max(1, min(int(limit), 500))
    url, params = WGER_API_URL, {"language": 2, "limit": min(batas, 100)}
    terkirim = 0
    while url and terkirim < batas:
        try:
            response = requests.get(url, params=params, headers={"User-Agent": USER_AGENT},
                                    timeout=timeout)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as exc:
            # "raise ... from exc" menyimpan penyebab asli sebagai rantai exception
            raise SumberDataError(f"Gagal mengambil data wger: {exc}") from exc
        for item in data.get("results", []):
            if terkirim >= batas:
                return
            yield normalisasi_latihan(item)
            terkirim += 1
        url, params = data.get("next"), None        # halaman berikutnya sudah lengkap di URL


def ambil_wger(limit: int = 150, timeout: int = 30) -> list[dict]:
    """Ambil daftar latihan dari API publik wger (mengumpulkan hasil generator)."""
    return list(iter_wger(limit, timeout))


def tulis_snapshot(data: list[dict], path: Path = SNAPSHOT) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def baca_snapshot(path: Path = SNAPSHOT) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def jalankan_impor(database: str, reference_dir: Path = REFERENCE_DIR,
                   snapshot: Path = SNAPSHOT, limit: int = 150,
                   offline: bool = False) -> dict:
    """Impor hasil scraping dan katalog wger ke database. Mengembalikan ringkasan."""
    init_db(database)
    referensi = muat_referensi(Path(reference_dir))
    jumlah_referensi = simpan_referensi(database, referensi)

    if offline:
        latihan = baca_snapshot(Path(snapshot))
    else:
        latihan = ambil_wger(limit)
        tulis_snapshot(latihan, Path(snapshot))
    jumlah_latihan = simpan_latihan(database, latihan)
    basket = baca_snapshot(Path(LATIHAN_BASKET)) if Path(LATIHAN_BASKET).exists() else []
    simpan_latihan(database, basket)
    return {
        "latihan_basket": len(basket),
        "referensi_dibaca": len(referensi),
        "referensi_baru": jumlah_referensi,
        "latihan_diimpor": jumlah_latihan,
        "database": str(database),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Impor referensi scraping dan katalog wger.")
    parser.add_argument("--database", default=DATABASE)
    parser.add_argument("--reference-dir", default=str(REFERENCE_DIR))
    parser.add_argument("--snapshot", default=str(SNAPSHOT))
    parser.add_argument("--limit", type=int, default=150)
    parser.add_argument("--offline", action="store_true",
                        help="Gunakan snapshot wger tanpa memanggil API.")
    args = parser.parse_args()
    hasil = jalankan_impor(args.database, Path(args.reference_dir), Path(args.snapshot),
                           args.limit, args.offline)
    print(json.dumps(hasil, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
