import os
import time
import threading
import sqlite3
from datetime import datetime
from functools import wraps

import requests
from flask import Flask, request, session, jsonify, Response
from werkzeug.security import generate_password_hash, check_password_hash

import config

app = Flask(__name__, static_folder="../frontend", static_url_path="")
app.secret_key = config.SECRET_KEY

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kantin.db")
HASH = generate_password_hash(config.ADMIN_SANDI)
BATAS = 15                      # detik untuk membayar setelah snack diambil

esp = {"terakhir": 0}           # kapan ESP8266 terakhir melapor
pesan = {"l1": "", "l2": "", "bunyi": 0, "sampai": 0}   # pesan sementara di LCD


# ---------- alat bantu ----------

def q(sql, args=(), satu=False):
    """Jalankan perintah SQL. satu=True -> ambil 1 baris saja."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cur = con.execute(sql, args)
    hasil = cur.fetchone() if satu else cur.fetchall()
    con.commit()
    con.close()
    return hasil


def jam():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def rp(n):
    return "Rp" + format(n, ",").replace(",", ".")


def kirim_telegram(chat_id, teks):
    if not config.TOKEN_BOT or not chat_id:
        print("[Telegram dilewati]", teks)
        return

    def kirim():
        try:
            url = "https://api.telegram.org/bot" + config.TOKEN_BOT + "/sendMessage"
            requests.post(url, data={"chat_id": chat_id, "text": teks}, timeout=5)
        except Exception as e:
            print("Telegram gagal:", e)

    threading.Thread(target=kirim, daemon=True).start()


def simpan(p, s, saldo, jenis):
    """Catat ke riwayat. p = pelanggan (boleh None), s = slot."""
    uid = p["uid"] if p else "-"
    nama = p["nama"] if p else "-"
    q("INSERT INTO transaksi (waktu, uid, nama, slot, barang, harga, saldo, jenis) "
      "VALUES (?,?,?,?,?,?,?,?)",
      (jam(), uid, nama, s["id"], s["barang"], s["harga"], saldo, jenis))


def pesan_baru(l1, l2, bunyi=0):
    pesan.update(l1=l1, l2=l2, bunyi=bunyi, sampai=time.time() + 3)


def tampilan():
    """Teks LCD yang harus ditampilkan ESP8266 saat ini."""
    if time.time() < pesan["sampai"]:
        b = pesan["bunyi"]
        pesan["bunyi"] = 0          # buzzer cukup bunyi sekali
        return {"l1": pesan["l1"], "l2": pesan["l2"], "bunyi": b}

    s = q("SELECT * FROM slot WHERE status='menunggu' ORDER BY mulai LIMIT 1", satu=True)
    if s:
        return {"l1": "Tempel kartu", "l2": s["barang"] + " " + str(s["harga"]), "bunyi": 0}
    if q("SELECT 1 FROM slot WHERE status='siaga'", satu=True):
        return {"l1": "Kantin Pintar", "l2": "Silakan ambil", "bunyi": 0}
    return {"l1": "Slot nonaktif", "l2": "Isi ulang dulu", "bunyi": 0}


def selisih(s):
    q("UPDATE slot SET status='nonaktif', mulai=0 WHERE id=?", (s["id"],))
    simpan(None, s, 0, "selisih")
    pesan_baru("SELISIH!", "Belum membayar", 1500)
    kirim_telegram(config.CHAT_ID, "SELISIH: " + s["barang"] + " diambil tanpa pembayaran (" + jam() + ")")


def siapkan_db():
    q("CREATE TABLE IF NOT EXISTS pelanggan "
      "(uid TEXT PRIMARY KEY, nama TEXT, saldo INTEGER, chat_id TEXT)")
    q("CREATE TABLE IF NOT EXISTS slot "
      "(id INTEGER PRIMARY KEY, barang TEXT, harga INTEGER, "
      "status TEXT DEFAULT 'nonaktif', ir INTEGER DEFAULT 0, mulai REAL DEFAULT 0)")
    q("CREATE TABLE IF NOT EXISTS transaksi "
      "(id INTEGER PRIMARY KEY AUTOINCREMENT, waktu TEXT, uid TEXT, nama TEXT, "
      "slot INTEGER, barang TEXT, harga INTEGER, saldo INTEGER, jenis TEXT)")
    if not q("SELECT 1 FROM slot", satu=True):
        q("INSERT INTO slot (id, barang, harga) VALUES (1, 'Snack A', 3000)")
        q("INSERT INTO slot (id, barang, harga) VALUES (2, 'Snack B', 3000)")
    if not q("SELECT 1 FROM pelanggan", satu=True):
        q("INSERT INTO pelanggan VALUES (?,?,?,?)",
          ("F319B8FC", "Pelanggan 1", 10000, config.CHAT_ID))


# ---------- penjaga pintu ----------

def wajib_login(f):
    @wraps(f)
    def h(*a, **k):
        if not session.get("login"):
            return jsonify(pesan="Belum login"), 401
        return f(*a, **k)
    return h


def wajib_kunci(f):
    @wraps(f)
    def h(*a, **k):
        if request.headers.get("X-API-KEY") != config.API_KEY:
            return jsonify(pesan="Kunci salah"), 403
        return f(*a, **k)
    return h


# ---------- untuk ESP8266 ----------

@app.post("/api/esp/status")
@wajib_kunci
def esp_status():
    """ESP melapor kondisi IR tiap 1 detik. Contoh: {"ir": [1, 0]} (1 = ada snack)"""
    esp["terakhir"] = time.time()
    ir = (request.get_json(silent=True) or {}).get("ir", [])
    nanti = time.time()
    for s in q("SELECT * FROM slot"):
        ada = 1 if (s["id"] - 1 < len(ir) and ir[s["id"] - 1]) else 0
        q("UPDATE slot SET ir=? WHERE id=?", (ada, s["id"]))
        if s["status"] == "siaga" and not ada:
            q("UPDATE slot SET status='menunggu', mulai=? WHERE id=?", (nanti, s["id"]))
        elif s["status"] == "menunggu" and nanti - s["mulai"] > BATAS:
            selisih(s)
    return jsonify(tampilan())


@app.post("/api/esp/tap")
@wajib_kunci
def esp_tap():
    """ESP melapor ada kartu ditempel. Contoh: {"uid": "F319B8FC"}"""
    uid = (request.get_json(silent=True) or {}).get("uid", "").upper()
    p = q("SELECT * FROM pelanggan WHERE uid=?", (uid,), True)
    if not p:
        pesan_baru("Kartu tidak", "dikenal", 600)
        return jsonify(tampilan())

    s = q("SELECT * FROM slot WHERE status='menunggu' ORDER BY mulai LIMIT 1", satu=True)
    if not s:                                   # tidak ada yang perlu dibayar
        pesan_baru("Saldo kamu", rp(p["saldo"]), 100)
        return jsonify(tampilan())

    if p["saldo"] < s["harga"]:
        pesan_baru("Saldo kurang", rp(p["saldo"]), 600)
        return jsonify(tampilan())

    baru = p["saldo"] - s["harga"]
    q("UPDATE pelanggan SET saldo=? WHERE uid=?", (baru, uid))
    q("UPDATE slot SET status='nonaktif', mulai=0 WHERE id=?", (s["id"],))
    simpan(p, s, baru, "bayar")
    pesan_baru("Berhasil!", "Saldo " + rp(baru), 150)
    kirim_telegram(p["chat_id"], "Halo " + p["nama"] + ", pembelian " + s["barang"] + " "
                   + rp(s["harga"]) + " berhasil. Sisa saldo " + rp(baru) + ".")
    return jsonify(tampilan())


# ---------- untuk web kantin (admin) ----------

@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    if d.get("user") == config.ADMIN_USER and check_password_hash(HASH, d.get("sandi", "")):
        session["login"] = True
        return jsonify(ok=True)
    return jsonify(pesan="Username atau sandi salah"), 401


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/slot")
@wajib_login
def lihat_slot():
    daftar = []
    for s in q("SELECT * FROM slot"):
        d = dict(s)
        d["sisa"] = 0
        if s["status"] == "menunggu":
            d["sisa"] = max(0, int(BATAS - (time.time() - s["mulai"])))
        daftar.append(d)
    return jsonify(slot=daftar, alat_online=(time.time() - esp["terakhir"] < 5))


@app.post("/api/slot/<int:id>/aktifkan")
@wajib_login
def aktifkan(id):
    s = q("SELECT * FROM slot WHERE id=?", (id,), True)
    if not s:
        return jsonify(pesan="Slot tidak ada"), 404
    if s["status"] != "nonaktif":
        return jsonify(pesan="Slot sudah aktif atau sedang menunggu bayar"), 400
    if not s["ir"]:
        return jsonify(pesan="Slot kosong, isi snack dulu"), 400
    q("UPDATE slot SET status='siaga' WHERE id=?", (id,))
    return jsonify(ok=True)


@app.post("/api/slot/<int:id>/nonaktifkan")
@wajib_login
def nonaktifkan(id):
    q("UPDATE slot SET status='nonaktif', mulai=0 WHERE id=? AND status='siaga'", (id,))
    return jsonify(ok=True)


@app.post("/api/slot/<int:id>/batal")
@wajib_login
def batal(id):
    s = q("SELECT * FROM slot WHERE id=?", (id,), True)
    if not s or s["status"] != "menunggu":
        return jsonify(pesan="Tidak ada transaksi yang bisa dibatalkan"), 400
    if not s["ir"]:
        return jsonify(pesan="Snack belum dikembalikan ke slot"), 400
    q("UPDATE slot SET status='siaga', mulai=0 WHERE id=?", (id,))
    simpan(None, s, 0, "batal")
    return jsonify(ok=True)


@app.get("/api/transaksi")
@wajib_login
def lihat_transaksi():
    return jsonify([dict(r) for r in q("SELECT * FROM transaksi ORDER BY id DESC LIMIT 50")])


@app.get("/api/transaksi.csv")
@wajib_login
def unduh_csv():
    baris = ["waktu,pelanggan,slot,barang,harga,saldo,jenis"]
    for r in q("SELECT * FROM transaksi ORDER BY id DESC"):
        baris.append(",".join(str(r[k]) for k in
                     ["waktu", "nama", "slot", "barang", "harga", "saldo", "jenis"]))
    return Response("\n".join(baris), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=riwayat.csv"})


@app.get("/api/pelanggan")
@wajib_login
def lihat_pelanggan():
    return jsonify([dict(r) for r in q("SELECT * FROM pelanggan")])


@app.post("/api/pelanggan")
@wajib_login
def simpan_pelanggan():
    d = request.get_json(silent=True) or {}
    q("INSERT OR REPLACE INTO pelanggan VALUES (?,?,?,?)",
      (d.get("uid", "").upper(), d.get("nama", ""), int(d.get("saldo", 0)), d.get("chat_id", "")))
    return jsonify(ok=True)


@app.post("/api/tes-telegram")
@wajib_login
def tes_telegram():
    kirim_telegram(config.CHAT_ID, "Tes notifikasi Kantin Pintar berhasil.")
    return jsonify(ok=True)


@app.get("/")
def beranda():
    return app.send_static_file("login.html")


if __name__ == "__main__":
    siapkan_db()
    app.run(host="0.0.0.0", port=5000)