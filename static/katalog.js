// Halaman katalog: ambil data dari /api/latihan lalu tampilkan sebagai kartu,
// ringkasan metrik, dan tabel ringkas.
const daftar = document.getElementById("daftar");
const info = document.getElementById("info");
const tabel = document.getElementById("tabel-latihan");
const kontrol = ["level", "alat", "otot"].map((id) => document.getElementById(id));
const metrik = {
  total: document.getElementById("m-total"),
  level: document.getElementById("m-level"),
  alat: document.getElementById("m-alat"),
};
const halamanEl = document.getElementById("halaman");
const sebelumnya = document.getElementById("sebelumnya");
const berikutnya = document.getElementById("berikutnya");
const BATAS_PER_HALAMAN = 20;
let offset = 0, total = 0;

// Terjemahan hanya untuk tampilan; nilai di database tidak diubah supaya filter tetap jalan.
const TERJEMAHAN = {
  level: {
    pemula: "Pemula", menengah: "Menengah", lanjutan: "Lanjutan",
  },
  kategori: {
    legs: "Kaki", chest: "Dada", abs: "Perut", arms: "Tangan",
    back: "Punggung", shoulders: "Bahu", glutes: "Pantat",
    dribble: "Dribble", shooting: "Shooting", passing: "Umpan",
    finishing: "Finishing", defense: "Bertahan", footwork: "Footwork",
    kebugaran: "Kebugaran", permainan: "Permainan",
  },
  alat: {
    "tanpa alat": "Tanpa alat", none: "Tanpa alat", bola: "Bola",
    "bola, ring": "Bola, ring", "bola, rekan": "Bola, rekan",
    "bola, dinding": "Bola, dinding", "bola, bola kedua": "Dua bola",
    "bola, ring, rekan": "Bola, ring, rekan", tali: "Tali", ring: "Ring",
    rekan: "Rekan",
  },
};

function terjemah(kelompok, nilai) {
  if (!nilai) return "-";
  const kunci = String(nilai).trim().toLowerCase();
  const peta = TERJEMAHAN[kelompok] || {};
  return Object.prototype.hasOwnProperty.call(peta, kunci) ? peta[kunci] : nilai;
}

function teksPilihan(id) {
  const el = document.getElementById(id);
  return el.selectedOptions[0]?.textContent || "Semua";
}

function buatKartu(item) {
  const kartu = document.createElement("article");
  kartu.className = "kartu";
  const judul = document.createElement("h3");
  judul.textContent = item.name;               // textContent: aman dari kode berbahaya
  kartu.appendChild(judul);
  [[terjemah("level", item.level), ""], [terjemah("kategori", item.category), ""],
   [terjemah("alat", item.equipment), "emas"]].forEach(([teks, kelas]) => {
    if (!teks) return;
    const chip = document.createElement("span");
    chip.className = "chip " + kelas;
    chip.textContent = teks;
    kartu.appendChild(chip);
  });
  const deskripsi = document.createElement("p");
  const teks = (item.description || "Belum ada deskripsi.").trim();
  deskripsi.textContent = teks.length > 220 ? teks.slice(0, 220).trimEnd() + "..." : teks;
  kartu.appendChild(deskripsi);
  return kartu;
}

function buatBaris(item) {
  const baris = document.createElement("tr");
  [
    ["Nama", item.name],
    ["Level", terjemah("level", item.level)],
    ["Kategori", terjemah("kategori", item.category)],
    ["Alat", terjemah("alat", item.equipment)],
  ].forEach(([label, nilai]) => {
    const sel = document.createElement("td");
    sel.dataset.label = label;
    sel.textContent = nilai;
    baris.appendChild(sel);
  });
  return baris;
}

function perbaruiMetrik(data) {
  metrik.total.textContent = String(data.count ?? data.latihan.length);
  metrik.level.textContent = teksPilihan("level");
  metrik.alat.textContent = teksPilihan("alat");
}

async function muat() {
  const params = new URLSearchParams({
    limit: String(BATAS_PER_HALAMAN),
    offset: String(offset),
  });
  kontrol.forEach((el) => { if (el.value) params.set(el.id, el.value); });
  info.textContent = "Memuat...";
  try {
    const res = await fetch("/api/latihan?" + params.toString());
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Gagal memuat data.");
    total = data.count ?? data.latihan.length;
    daftar.replaceChildren(...data.latihan.map(buatKartu));
    tabel.replaceChildren(...data.latihan.map(buatBaris));
    perbaruiMetrik(data);
    const halaman = Math.floor(offset / BATAS_PER_HALAMAN) + 1;
    const maks = Math.max(1, Math.ceil(total / BATAS_PER_HALAMAN));
    halamanEl.textContent = `Halaman ${halaman} / ${maks} (${total} latihan)`;
    sebelumnya.disabled = offset <= 0;
    berikutnya.disabled = offset + BATAS_PER_HALAMAN >= total;
    info.textContent = total
      ? `Menampilkan ${data.latihan.length} dari ${total} latihan.`
      : "Tidak ada latihan yang cocok dengan filter.";
  } catch (err) {
    daftar.replaceChildren();
    tabel.replaceChildren();
    metrik.total.textContent = "0";
    halamanEl.textContent = "Halaman 1 / 1 (0 latihan)";
    sebelumnya.disabled = true; berikutnya.disabled = true;
    info.textContent = "";
    const pesan = document.createElement("p");
    pesan.className = "galat";
    pesan.textContent = err.message;
    daftar.appendChild(pesan);
  }
}

kontrol.forEach((el) => el.addEventListener("change", () => { offset = 0; muat(); }));
sebelumnya.addEventListener("click", () => {
  offset = Math.max(0, offset - BATAS_PER_HALAMAN); muat();
});
berikutnya.addEventListener("click", () => {
  offset += BATAS_PER_HALAMAN; muat();
});
document.getElementById("filter").addEventListener("submit", (e) => e.preventDefault());
muat();
