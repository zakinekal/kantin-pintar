# Kantin Pintar

Sistem kantin berbasis Internet of Things: pembayaran tap kartu RFID, deteksi barang
diambil tanpa bayar (selisih), notifikasi Telegram, dan dashboard web pengelola.
UAS Internet of Things dan Implementasinya (INF4323), Kelompok 1, UMKT 2026.

## Fitur
- Tap kartu RFID untuk membayar (saldo dummy di database)
- 2 sensor IR mendeteksi barang di 2 slot; tidak dibayar dalam 15 detik tercatat SELISIH
- Notifikasi Telegram ke pemilik kartu dan ke pengelola kantin
- Dashboard web: status slot, aktifkan/nonaktifkan/batalkan, riwayat (CSV), data pelanggan

## Arsitektur
ESP8266 (RC522, 2 IR, LCD I2C, buzzer) -> WiFi, HTTP+JSON -> server Flask + SQLite -> web dan Telegram Bot.
Semua keputusan (bayar/selisih, teks LCD, notifikasi) ada di server.

## Struktur
backend/   server Flask (app.py), config.example.py
frontend/  halaman web (login, dashboard, riwayat, pelanggan)
esp8266/kantin/  kantin.ino, secrets.example.h

## Koneksi pin (NodeMCU ESP8266)
| Komponen | Pin |
|---|---|
| RC522 | SDA D8, SCK D5, MOSI D7, MISO D6, RST 3V3, 3.3V 3V3 |
| LCD I2C | SDA D2, SCL D1, VCC VV (5V) |
| IR 1 | OUT D0, VCC 3V3 |
| IR 2 | OUT RX (GPIO3), VCC 3V3 |
| Buzzer | (+) D4 |

## Menjalankan
1. Server: `pip install flask requests`; salin `backend/config.example.py` menjadi `backend/config.py` dan isi;
   lalu `cd backend` dan `python app.py`. Buka `http://IP-laptop:5000`.
2. ESP8266: di Arduino IDE pasang library MFRC522, LiquidCrystal I2C, ArduinoJson (v7);
   salin `secrets.example.h` menjadi `secrets.h` di folder `esp8266/kantin` dan isi;
   pilih board NodeMCU 1.0; upload `kantin.ino`. Saat upload, lepas sementara kabel D8, D4, D0, dan RX.

## Batasan
Sensor IR hanya mendeteksi ada/tidak barang (tidak menghitung satuan). Saldo berupa data dummy.

## Catatan sumber
Kode dikembangkan dengan bantuan AI (Claude, Anthropic) sebagai referensi, lalu diuji,
dipahami, dan disesuaikan oleh tim.

## Anggota
Ahmad Saifuddin Dzaki, Nur Aulia Maharani, Tatia Dwi Ersya, Satriani.
