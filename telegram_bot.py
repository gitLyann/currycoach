"""Telegram Bot CurryCoach: tanya, latihan, catat, laporan, dan lapangan."""
from __future__ import annotations

import time
from datetime import date

import requests

from analytics.laporan import format_laporan, ringkasan_mingguan
from analytics.rekomendasi import format_rekomendasi, rekomendasi
from chatbot.database import (
    ambil_latihan, ambil_riwayat, cari_latihan, daftar_sesi_telegram,
    info_sesi_aktif, latihan_populer, pengguna_perlu_pengingat, pilih_sesi_telegram,
    sesi_aktif_telegram, sesi_baru_telegram, simpan_pesan, simpan_sesi_latihan,
)
from chatbot.handlers import format_latihan, parameter_latihan
from chatbot.model import Latihan
from chatbot.tautan import MASA_BERLAKU_DETIK, buat_token
from config import CURRYCOACH_API_URL, DATABASE, SECRET_KEY, TELEGRAM_BOT_TOKEN
from services.osm import cari_lapangan_bertahap

TOKEN = TELEGRAM_BOT_TOKEN
APP_BASE_URL = CURRYCOACH_API_URL
API_URL = f"https://api.telegram.org/bot{TOKEN}"
USER_AGENT = "CurryCoachTelegramBot/2.0"
_sessions: dict[int, requests.Session] = {}
_pending: dict[int, dict] = {}
_konteks: dict[int, dict] = {}


def telegram(method: str, payload: dict | None = None, timeout: int = 40):
    response = requests.post(f"{API_URL}/{method}", json=payload or {}, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))
    return data.get("result")


def kirim(chat_id: int, text: str, **kwargs):
    hasil = telegram("sendMessage", {"chat_id": chat_id, "text": text, **kwargs})
    konteks = _konteks.get(chat_id)
    if konteks:
        try:
            simpan_pesan(DATABASE, konteks["session_id"], "currycoach", "bot",
                         text, intent=konteks.get("intent"))
        except Exception:
            pass
    return hasil


def mulai_konteks(chat_id: int, user_id: int, teks: str, ident: dict,
                  intent: str = "perintah") -> str:
    """Pastikan user & sesi dikenal, simpan pesan user, siapkan konteks balasan."""
    session_id = sesi_aktif_telegram(
        DATABASE, user_id,
        username=ident.get("username", ""),
        first_name=ident.get("first_name", ""),
    )
    if teks:
        simpan_pesan(DATABASE, session_id, "currycoach", "user", teks)
    _konteks[chat_id] = {"session_id": session_id, "intent": intent}
    return session_id


def keyboard_lokasi(chat_id: int):
    return kirim(chat_id,
        "Bagikan lokasi melalui tombol di bawah agar CurryCoach dapat mencari lapangan basket terdekat.",
        reply_markup={"keyboard": [[{"text": "📍 Bagikan lokasi", "request_location": True}]],
                      "resize_keyboard": True, "one_time_keyboard": True})


def jawab_pertanyaan(chat_id: int, user_id: int, pertanyaan: str,
                     session_id: str | None = None):
    if not pertanyaan:
        return kirim(chat_id, "Format: /tanya pertanyaan kamu\nContoh: /tanya bagaimana cara melakukan free throw?")
    session = _sessions.setdefault(user_id, requests.Session())
    try:
        response = session.post(
            f"{APP_BASE_URL}/api/chat",
            json={"message": pertanyaan, "theme": "currycoach",
                  "session_id": session_id, "simpan_riwayat": False},
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        return kirim(chat_id, data.get("reply", "Maaf, belum ada jawaban."))
    except requests.RequestException:
        return kirim(chat_id, "Layanan chatbot web belum dapat dihubungi. Pastikan Flask berjalan dan CURRYCOACH_API_URL benar.")


def daftar_latihan(chat_id: int, argumen: str):
    parameter = parameter_latihan(argumen or "pemula")
    parameter["limit"] = 5
    items = cari_latihan(DATABASE, **parameter)
    return kirim(chat_id, format_latihan(items))


def format_pilihan(items: list[dict]) -> str:
    baris = ["Pilih nomor latihan, atau ketik kata kunci lain (mis. dribble, free throw, squat):"]
    baris.extend(f"{i}. {Latihan.dari_dict(item).ringkas()}" for i, item in enumerate(items, 1))
    return "\n".join(baris)


def simpan_dan_balas(chat_id: int, user_id: int, latihan: dict, durasi: int, tembakan: int,
                     lewati_tembakan: bool = False):
    """Simpan sesi lalu kirim konfirmasi. Jumlah tembakan hanya disebut untuk latihan shooting."""
    simpan_sesi_latihan(DATABASE, user_id, latihan["id"], durasi, tembakan)
    objek = Latihan.dari_dict(latihan)
    rincian = f", {tembakan} tembakan masuk" if objek.butuh_hasil_tembakan() and not lewati_tembakan else ""
    return kirim(chat_id, f"Tersimpan: {objek.name}, {durasi} menit{rincian}. "
                          "Ketik /laporan untuk melihat progres atau /dashboard untuk grafiknya.")


def mulai_catat(chat_id: int, user_id: int, argumen: str):
    bagian = argumen.split()
    if len(bagian) >= 2 and bagian[0].isdigit():          # jalan pintas: /catat <id> <menit> [tembakan]
        latihan = ambil_latihan(DATABASE, bagian[0])
        if latihan is None:
            return kirim(chat_id, "Nomor latihan tidak ditemukan. Ketik /latihan untuk melihat daftar.")
        try:
            durasi = int(bagian[1])
            tembakan = int(bagian[2]) if len(bagian) > 2 else 0
        except ValueError:
            return kirim(chat_id, "Format: /catat <id> <durasi_menit> [tembakan_masuk]")
        if durasi <= 0 or tembakan < 0:
            return kirim(chat_id, "Durasi harus positif dan tembakan tidak boleh negatif.")
        return simpan_dan_balas(chat_id, user_id, latihan, durasi, tembakan)

    items = latihan_populer(DATABASE, limit=6) or cari_latihan(DATABASE, limit=6)
    _pending[user_id] = {"langkah": "pilih", "items": items}
    return kirim(chat_id, "Latihan apa yang kamu lakukan?\n" + format_pilihan(items))


def lanjut_catat(chat_id: int, user_id: int, teks: str) -> bool:
    state = _pending.get(user_id)
    if not state:
        return False
    teks = teks.strip()
    if state["langkah"] == "pilih":
        if teks.isdigit():
            if not (1 <= int(teks) <= len(state["items"])):
                return kirim(chat_id, "Nomor tidak ada di daftar. Kirim nomor yang tersedia atau ketik kata kunci.")
            state["latihan"] = state["items"][int(teks) - 1]
            state["langkah"] = "durasi"
            return kirim(chat_id, f"{state['latihan']['name']}. Berapa menit kamu berlatih?")
        hasil = cari_latihan(DATABASE, kata=teks, limit=5)           # pencarian dengan kata kunci
        if not hasil:
            return kirim(chat_id, "Tidak ada latihan dengan kata itu. Coba kata lain, misalnya dribble atau squat.")
        state["items"] = hasil
        return kirim(chat_id, format_pilihan(hasil))
    if state["langkah"] == "durasi":
        try:
            durasi = int(teks)
            if durasi <= 0:
                raise ValueError
        except ValueError:
            return kirim(chat_id, "Durasi harus berupa angka positif dalam menit.")
        state["durasi"] = durasi
        # Polimorfisme: hanya latihan shooting (LatihanBasket) yang menanyakan tembakan masuk.
        if Latihan.dari_dict(state["latihan"]).butuh_hasil_tembakan():
            state["langkah"] = "tembakan"
            return kirim(chat_id, "Berapa tembakan yang masuk? (angka, atau ketik - untuk lewati)")
        _pending.pop(user_id, None)
        return simpan_dan_balas(chat_id, user_id, state["latihan"], durasi, 0)
    lewati = teks in {"-", "lewati", "skip"}
    try:
        tembakan = 0 if lewati else int(teks)
        if tembakan < 0:
            raise ValueError
    except ValueError:
        return kirim(chat_id, "Jumlah tembakan harus berupa angka, atau ketik - untuk lewati.")
    _pending.pop(user_id, None)
    return simpan_dan_balas(chat_id, user_id, state["latihan"], state["durasi"], tembakan, lewati)


def kirim_laporan(chat_id: int, user_id: int):
    ringkasan = ringkasan_mingguan(DATABASE, user_id)
    saran = rekomendasi(DATABASE, user_id, ringkasan)
    return kirim(chat_id, format_laporan(ringkasan) + "\n\n" + format_rekomendasi(saran))


def kirim_dashboard(chat_id: int, user_id: int):
    """Kirim tautan dashboard latihan pribadi (berlaku 24 jam)."""
    token = buat_token(SECRET_KEY, user_id)
    jam = MASA_BERLAKU_DETIK // 3600
    return kirim(chat_id,
                 f"📊 Dashboard latihanmu (berlaku {jam} jam):\n"
                 f"{APP_BASE_URL}/progres?t={token}\n\n"
                 "Tautan ini khusus untukmu, jangan dibagikan.",
                 disable_web_page_preview=True)


def info_sesi(chat_id: int, user_id: int):
    aktif = info_sesi_aktif(DATABASE, user_id)
    daftar = daftar_sesi_telegram(DATABASE, user_id)
    baris = [
        f"Sesi aktif: {aktif['label']} ({aktif['session_id'][:8]})",
        f"Pesan di sesi ini: {aktif['jumlah_pesan']}",
        "",
        "Daftar sesi kamu:",
    ]
    for nomor, item in enumerate(daftar, 1):
        penanda = " ← aktif" if item["aktif"] else ""
        baris.append(f"{nomor}. {item['label']} — {item['jumlah_pesan']} pesan{penanda}")
    baris.append("")
    baris.append("Ganti sesi: /session <nomor>")
    baris.append("Sesi baru: /session baru")
    return kirim(chat_id, "\n".join(baris))


def ganti_sesi(chat_id: int, user_id: int, argumen: str):
    if argumen.strip().lower() in {"baru", "new", "reset"}:
        session_id, label = sesi_baru_telegram(DATABASE, user_id)
        if chat_id in _konteks:
            _konteks[chat_id]["session_id"] = session_id
        return kirim(chat_id, f"{label} dibuat dan sekarang aktif.")
    pilihan = pilih_sesi_telegram(DATABASE, user_id, argumen.strip())
    if pilihan is None:
        return kirim(chat_id,
                     "Nomor sesi tidak valid. Ketik /session untuk melihat daftar.")
    if chat_id in _konteks:
        _konteks[chat_id]["session_id"] = pilihan["session_id"]
    return kirim(chat_id,
                 f"Beralih ke {pilihan['label']} ({pilihan['session_id'][:8]}).")


def info_user(chat_id: int, user_id: int, ident: dict):
    aktif = info_sesi_aktif(DATABASE, user_id)
    username = ident.get("username") or "-"
    nama = ident.get("first_name") or "-"
    return kirim(chat_id,
                 f"ID Telegram: {user_id}\nUsername: @{username}\nNama: {nama}\n"
                 f"Sesi aktif: {aktif['label']} ({aktif['session_id'][:8]})")


def riwayat_sesi(chat_id: int, user_id: int, limit: int = 5):
    session_id = info_sesi_aktif(DATABASE, user_id)["session_id"]
    pesan = ambil_riwayat(DATABASE, session_id, "currycoach", limit)
    if not pesan:
        return kirim(chat_id, "Belum ada riwayat pada sesi ini.")
    baris = ["Riwayat sesi ini (terbaru di bawah):"]
    for item in pesan:
        peran = "Kamu" if item["sender"] == "user" else "Bot"
        teks = str(item["text"]).replace("\n", " ")[:100]
        baris.append(f"- {peran}: {teks}")
    return kirim(chat_id, "\n".join(baris))


def format_lapangan(results: list[dict], radius: int = 5000) -> str:
    km = radius // 1000
    if not results:
        return (f"Belum ada lapangan basket yang tercatat di OpenStreetMap dalam radius {km} km. "
                "Data OSM di daerahmu mungkin belum lengkap. Kamu bisa membantu menambahkannya di openstreetmap.org.")
    lines = [f"🏀 Lapangan basket terdekat (radius pencarian {km} km):"]
    for i, item in enumerate(results, 1):
        jarak = f" · {item['jarak_km']} km" if item.get("jarak_km") is not None else ""
        address = f"\n   Lokasi: {item['address']}" if item.get("address") else ""
        lines.append(f"{i}. {item['name']}{jarak}{address}\n   {item['map_url']}")
    lines.append("\nData berasal dari OpenStreetMap; kelengkapan dan kondisi lapangan perlu diverifikasi.")
    return "\n\n".join(lines)


def proses_update(update: dict):
    message = update.get("message") or update.get("edited_message")
    if not message:
        return
    chat_id = message["chat"]["id"]
    ident = message.get("from", {})
    user_id = ident.get("id", chat_id)
    text = (message.get("text") or "").strip()
    lokasi = message.get("location")
    teks_tersimpan = text or ("[lokasi dikirim]" if lokasi else "")
    intent = "perintah" if text.startswith("/") else ("lapangan" if lokasi else "chat")
    session_id = mulai_konteks(chat_id, user_id, teks_tersimpan, ident, intent)
    try:
        if text.startswith("/") and user_id in _pending:
            _pending.pop(user_id, None)
        if not text.startswith("/") and user_id in _pending:
            lanjut_catat(chat_id, user_id, text)
            return
        if text.startswith("/start"):
            kirim(chat_id,
                "🏀 Selamat datang di CurryCoach!\n\n"
                "Perintah yang tersedia:\n"
                "/tanya <pertanyaan> — bertanya tentang basket\n"
                "/latihan [filter] — melihat katalog latihan (contoh: /latihan pemula tanpa alat kaki)\n"
                "/catat — mencatat sesi latihan\n"
                "/laporan — ringkasan dan saran perkembangan\n"
                "/dashboard — tautan dashboard latihan pribadi di web\n"
                "/lapangan — mencari lapangan basket di sekitar lokasimu\n"
                "/session — lihat/ganti sesi chat\n"
                "/session baru — mulai sesi baru\n"
                "/user — lihat identitas Telegram & sesi aktif\n"
                "/riwayat — lihat 5 pesan terakhir di sesi ini\n\n"
                "Bot ini terhubung dengan mesin chatbot CurryCoach.")
        elif text.startswith("/tanya"):
            jawab_pertanyaan(chat_id, user_id, text[len("/tanya"):].strip(), session_id)
        elif text.startswith("/latihan"):
            daftar_latihan(chat_id, text[len("/latihan"):].strip())
        elif text.startswith("/catat"):
            mulai_catat(chat_id, user_id, text[len("/catat"):].strip())
        elif text.startswith("/laporan"):
            kirim_laporan(chat_id, user_id)
        elif text.startswith("/dashboard"):
            kirim_dashboard(chat_id, user_id)
        elif text.startswith("/lapangan"):
            keyboard_lokasi(chat_id)
        elif text.startswith("/session"):
            argumen = text[len("/session"):].strip()
            if argumen:
                ganti_sesi(chat_id, user_id, argumen)
            else:
                info_sesi(chat_id, user_id)
        elif text.startswith("/reset"):
            ganti_sesi(chat_id, user_id, "baru")
        elif text.startswith("/user") or text.startswith("/id"):
            info_user(chat_id, user_id, ident)
        elif text.startswith("/riwayat") or text.startswith("/history"):
            riwayat_sesi(chat_id, user_id)
        elif lokasi:
            try:
                results, radius = cari_lapangan_bertahap(lokasi["latitude"], lokasi["longitude"])
                kirim(chat_id, format_lapangan(results, radius),
                      reply_markup={"remove_keyboard": True}, disable_web_page_preview=True)
            except Exception:
                kirim(chat_id, "Pencarian lapangan sedang gagal. Coba lagi beberapa saat.")
        elif text:
            kirim(chat_id,
                  "Gunakan /tanya <pertanyaan>, /latihan, /catat, /laporan, /dashboard, "
                  "/lapangan, /session, /user, atau /riwayat.")
    finally:
        _konteks.pop(chat_id, None)


def kirim_pengingat(hari: int = 2) -> list[int]:
    """Ingatkan pengguna yang belum mencatat latihan beberapa hari."""
    ids = pengguna_perlu_pengingat(DATABASE, hari)
    for user_id in ids:
        pesan = ("🏀 Sudah {hari} hari sejak sesi terakhirmu. "
                 "Luangkan 15 menit untuk latihan hari ini!").format(hari=hari)
        try:
            session_id = sesi_aktif_telegram(DATABASE, user_id)
            simpan_pesan(DATABASE, session_id, "currycoach", "bot", pesan,
                         intent="pengingat")
            kirim(user_id, pesan)
        except Exception:
            continue
    return ids


def main():
    if not TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN belum diatur. Isi di file .env.")
    offset = None
    terakhir_pengingat = None
    print("CurryCoach Telegram Bot aktif. Tekan Ctrl+C untuk berhenti.")
    while True:
        try:
            updates = telegram("getUpdates", {"offset": offset, "timeout": 30}, timeout=40)
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    proses_update(update)
                except Exception as exc:
                    print(f"Gagal memproses update {update.get('update_id')}: {exc}")
            hari_ini = date.today()
            if terakhir_pengingat != hari_ini:
                kirim_pengingat()
                terakhir_pengingat = hari_ini
        except KeyboardInterrupt:
            print("\nBot dihentikan.")
            break
        except Exception as exc:
            print(f"Koneksi Telegram bermasalah: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    main()
