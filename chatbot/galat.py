"""Kelas exception buatan sendiri (PE2 Modul 2 dan 3).

Hierarki:
    Exception
    └── CurryCoachError           dasar semua galat aplikasi
        ├── DataTidakValidError   isian pengguna atau admin tidak memenuhi aturan
        └── SumberDataError       sumber data luar (API, berkas) tidak bisa dipakai
"""


class CurryCoachError(Exception):
    """Kelas dasar semua galat khusus CurryCoach, supaya mudah ditangkap sekaligus."""


class DataTidakValidError(CurryCoachError):
    """Data tidak valid. Menyimpan daftar rincian masalah di atribut `detail`."""

    def __init__(self, pesan: str, detail: list[str] | None = None):
        super().__init__(pesan)          # meneruskan pesan ke kelas induk
        self.detail = list(detail or [])


class SumberDataError(CurryCoachError):
    """Sumber data eksternal (API atau berkas) gagal dibaca."""
