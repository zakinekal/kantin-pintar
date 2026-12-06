#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include <WiFiClient.h>
#include <ArduinoJson.h>
#include <SPI.h>
#include <MFRC522.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include "secrets.h"

#define PIN_SS     D8
#define PIN_IR1    D0
#define PIN_IR2    3
#define PIN_BUZZER D4

const unsigned long JEDA_IR = 500;                // IR harus stabil 0,5 detik

MFRC522 rfid(PIN_SS, 255);                        // 255 = pin RST tidak dipakai
LiquidCrystal_I2C lcd(0x27, 16, 2);               // kalau kosong, coba 0x3F

bool irStabil[2];
bool irMentah[2];
unsigned long waktuUbah[2];
unsigned long terakhirLapor = 0;
String lastL1 = "";
String lastL2 = "";

// ---------- LCD dan buzzer ----------

String rata(String s) {
  while (s.length() < 16) s += " ";
  return s.substring(0, 16);
}

void tampil(String a, String b) {
  if (a == lastL1 && b == lastL2) return;         // tidak berubah, jangan ditulis ulang
  lastL1 = a;
  lastL2 = b;
  lcd.setCursor(0, 0);
  lcd.print(rata(a));
  lcd.setCursor(0, 1);
  lcd.print(rata(b));
}

void bunyi(int ms) {
  tone(PIN_BUZZER, 2000, ms);
  delay(ms);
}

// ---------- sensor IR (diredam) ----------

void bacaIR() {
  bool sekarang[2];
  sekarang[0] = (digitalRead(PIN_IR1) == LOW);    // LOW = ada snack
  sekarang[1] = (digitalRead(PIN_IR2) == LOW);
  for (int i = 0; i < 2; i++) {
    if (sekarang[i] != irMentah[i]) {
      irMentah[i] = sekarang[i];
      waktuUbah[i] = millis();
    }
    if (millis() - waktuUbah[i] > JEDA_IR) {
      irStabil[i] = irMentah[i];
    }
  }
}

// ---------- komunikasi dengan server ----------

String kirim(String jalur, String isi) {
  WiFiClient klien;
  HTTPClient http;
  http.setTimeout(2000);
  http.begin(klien, String("http://") + SERVER + ":5000" + jalur);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-KEY", KUNCI);
  int kode = http.POST(isi);
  String jawab = "";
  if (kode == 200) jawab = http.getString();
  else Serial.println("HTTP gagal, kode: " + String(kode));
  http.end();
  return jawab;
}

void tampilkanJawaban(String jawab) {
  if (jawab == "") {
    tampil("Server putus", "Cek laptop");
    return;
  }
  JsonDocument doc;
  if (deserializeJson(doc, jawab)) {
    tampil("Data error", "");
    return;
  }
  tampil(doc["l1"] | "", doc["l2"] | "");
  int b = doc["bunyi"] | 0;
  if (b > 0) bunyi(b);
}

void lapor() {
  String isi = "{\"ir\":[" + String(irStabil[0] ? 1 : 0) + "," + String(irStabil[1] ? 1 : 0) + "]}";
  tampilkanJawaban(kirim("/api/esp/status", isi));
}

String bacaUID() {
  String uid = "";
  for (byte i = 0; i < rfid.uid.size; i++) {
    if (rfid.uid.uidByte[i] < 0x10) uid += "0";
    uid += String(rfid.uid.uidByte[i], HEX);
  }
  uid.toUpperCase();
  return uid;
}

void cekKartu() {
  if (!rfid.PICC_IsNewCardPresent()) return;
  if (!rfid.PICC_ReadCardSerial()) return;

  String uid = bacaUID();
  Serial.println("UID: " + uid);
  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();

  tampilkanJawaban(kirim("/api/esp/tap", "{\"uid\":\"" + uid + "\"}"));
}

// ---------- program utama ----------

void setup() {
  Serial.begin(115200);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_IR1, INPUT);

  Wire.begin(D2, D1);                             // SDA, SCL
  lcd.init();
  lcd.backlight();

  SPI.begin();
  rfid.PCD_Init();

  irMentah[0] = irStabil[0] = (digitalRead(PIN_IR1) == LOW);
  irMentah[1] = irStabil[1] = (digitalRead(PIN_IR2) == LOW);
  waktuUbah[0] = waktuUbah[1] = millis();

  tampil("Menyambung WiFi", WIFI_NAMA);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_NAMA, WIFI_SANDI);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
    Serial.print(".");
  }
  Serial.println("\nIP ESP: " + WiFi.localIP().toString());
  tampil("WiFi tersambung", WiFi.localIP().toString());
  delay(1500);
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    tampil("WiFi putus", "Menyambung...");
    delay(500);
    return;
  }

  bacaIR();

  if (millis() - terakhirLapor > 1000) {          // lapor ke server tiap 1 detik
    terakhirLapor = millis();
    lapor();
  }

  cekKartu();
}