"""Model objek untuk latihan (PE2 Modul 3: OOP).

Konsep yang dipakai:
  - class, objek, dan konstruktor __init__
  - variabel kelas (LEVEL_VALID, jumlah_dibuat) dan variabel instance (self.name, dst.)
  - enkapsulasi: atribut privat __deskripsi dengan property dan setter
  - pewarisan: LatihanBasket(Latihan), memakai super()
  - polimorfisme: butuh_hasil_tembakan() dan ringkas() ditimpa oleh subkelas
  - classmethod sebagai "pabrik" objek, serta __str__ dan __repr__
"""
from __future__ import annotations

from chatbot.galat import DataTidakValidError


class Latihan:
    """Satu latihan di katalog (latihan umum, misalnya dari wger)."""

    LEVEL_VALID = ("pemula", "menengah", "lanjutan")        # variabel kelas
    BATAS = {"name": 100, "category": 50, "equipment": 50, "muscles": 100, "description": 1000}
    jumlah_dibuat = 0                                        # penghitung objek yang pernah dibuat

    def __init__(self, name, category, level="pemula", equipment="", muscles="",
                 description="", id=None):
        galat: list[str] = []
        teks = {}
        for kolom, nilai in (("name", name), ("category", category),
                             ("equipment", equipment), ("muscles", muscles)):
            teks[kolom] = self._rapikan(kolom, nilai, galat)
        for kolom in ("name", "category"):
            if not teks[kolom]:
                galat.append(f"{kolom} wajib diisi.")
        level = str(level).strip().lower()
        if level not in self.LEVEL_VALID:
            galat.append("level harus salah satu dari: " + ", ".join(self.LEVEL_VALID) + ".")
        deskripsi = self._rapikan("description", description, galat)
        if galat:
            raise DataTidakValidError("Data latihan tidak valid.", galat)

        self.id = id                                         # variabel instance
        self.name = teks["name"]
        self.category = teks["category"]
        self.equipment = teks["equipment"]
        self.muscles = teks["muscles"]
        self.level = level
        self.__deskripsi = deskripsi                         # atribut privat (name mangling)
        Latihan.jumlah_dibuat += 1

    @classmethod
    def _rapikan(cls, kolom: str, nilai, galat: list[str]) -> str:
        """Pastikan nilai berupa teks dan tidak melebihi batas; tambahkan pesan ke `galat` jika salah."""
        if not isinstance(nilai, str):
            if nilai is None:
                return ""
            galat.append(f"{kolom} harus berupa teks.")
            return ""
        nilai = nilai.strip()
        if len(nilai) > cls.BATAS[kolom]:
            galat.append(f"{kolom} maksimal {cls.BATAS[kolom]} karakter.")
        return nilai

    # --- property: akses terkontrol ke atribut privat ---------------------------------
    @property
    def deskripsi(self) -> str:
        return self.__deskripsi

    @deskripsi.setter
    def deskripsi(self, nilai) -> None:
        galat: list[str] = []
        baru = self._rapikan("description", nilai, galat)
        if galat:
            raise DataTidakValidError("Deskripsi tidak valid.", galat)
        self.__deskripsi = baru

    # --- pabrik objek -------------------------------------------------------------------
    @classmethod
    def dari_dict(cls, data: dict) -> "Latihan":
        """Buat objek dari dictionary (baris database). Kategori basket menghasilkan LatihanBasket."""
        kategori = str(data.get("category") or "").strip().lower()
        kelas = LatihanBasket if kategori in LatihanBasket.KATEGORI_BASKET else Latihan
        return kelas(name=data.get("name"), category=data.get("category"),
                     level=data.get("level") or "pemula", equipment=data.get("equipment"),
                     muscles=data.get("muscles"), description=data.get("description"),
                     id=data.get("id"))

    def ke_dict(self) -> dict:
        return {"name": self.name, "category": self.category, "level": self.level,
                "equipment": self.equipment, "muscles": self.muscles,
                "description": self.deskripsi}

    # --- perilaku yang bisa ditimpa subkelas (polimorfisme) ------------------------------
    def butuh_hasil_tembakan(self) -> bool:
        """Apakah sesi latihan ini perlu mencatat tembakan masuk? Latihan umum: tidak."""
        return False

    def ringkas(self) -> str:
        return f"{self.name} ({self.category}, {self.level})"

    def __str__(self) -> str:
        return self.ringkas()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r}, category={self.category!r})"


class LatihanBasket(Latihan):
    """Latihan khusus basket (dribble, shooting, dan seterusnya). Mewarisi semua sifat Latihan."""

    KATEGORI_BASKET = ("dribble", "shooting", "passing", "finishing", "defense",
                       "kebugaran", "permainan")
    KATEGORI_TEMBAKAN = ("shooting",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)                    # panggil konstruktor kelas induk
        self.keterampilan = self.category.lower()            # atribut tambahan khusus subkelas

    def butuh_hasil_tembakan(self) -> bool:                  # method overriding
        return self.keterampilan in self.KATEGORI_TEMBAKAN

    def ringkas(self) -> str:                                # overriding + super()
        return "🏀 " + super().ringkas()
