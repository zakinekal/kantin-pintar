// Pembantu bersama untuk semua halaman

const $ = (id) => document.getElementById(id);

// api(url)        -> ambil data (GET)
// api(url, data)  -> kirim data (POST)
async function api(url, data) {
  const opsi = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
  const res = await fetch(url, opsi);
  if (res.status === 401 && url !== "/api/login") {
    location.href = "login.html";
    throw new Error("Belum login");
  }
  const hasil = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(hasil.pesan || "Terjadi kesalahan");
  return hasil;
}

function rp(n) {
  return "Rp" + Number(n).toLocaleString("id-ID");
}

// amankan teks sebelum ditampilkan di HTML
function esc(t) {
  const peta = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => peta[c]);
}

function pasangNav(aktif) {
  const menu = [["index.html", "Dashboard"], ["riwayat.html", "Riwayat"], ["pelanggan.html", "Pelanggan"]];
  $("nav").innerHTML =
    "<b>Kantin Pintar</b>" +
    menu.map((m) => '<a href="' + m[0] + '" class="' + (m[0] === aktif ? "aktif" : "") + '">' + m[1] + "</a>").join("") +
    '<button class="abu" onclick="keluar()">Keluar</button>';
}

async function keluar() {
  await api("/api/logout", {});
  location.href = "login.html";
}

function pesan(teks, salah) {
  const k = $("pesan");
  k.textContent = teks;
  k.className = "pesan " + (salah ? "salah" : "baik");
  setTimeout(() => (k.className = "pesan sembunyi"), 3000);
}

const NAMA_JENIS = { bayar: "Dibayar", selisih: "SELISIH", batal: "Dibatalkan" };