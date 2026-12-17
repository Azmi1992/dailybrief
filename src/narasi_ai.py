"""Narasi AI (ChatGPT/OpenAI) untuk DAILYBRIEF — dengan verifikasi angka dan cadangan otomatis.

Alur per tab:
  1. Program menyusun FAKTA (kalimat otomatis + angka yang sudah tervalidasi).
  2. Model menulis {headline, deck, tiga[3]} mengikuti pedoman gaya (config/gaya_narasi.md,
     diringkas dari skill pengguna "narasi-ekonomi" dan "azmi-style-narasi").
  3. Setiap angka dalam keluaran harus ada di FAKTA; kata terlarang ("pangsa", proyeksi) ditolak.
  4. Bila gagal (tanpa kunci, API error, angka tak cocok), tab memakai kalimat otomatis.
Narasi disimpan per sidik FAKTA sehingga API hanya dipanggil bila fakta berubah.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

import requests
import yaml

from . import konfigurasi as K

API = "https://api.openai.com/v1"
POLA_ANGKA = re.compile(r"\d[\d.]*(?:,\d+)?")
TERLARANG = re.compile(r"\b(pangsa|porsi|proporsi|andil|proyeksi|diproyeksikan|diperkirakan akan|akan mencapai|rata-rata dunia)\b", re.I)
VERSI_NARASI = "azmi-asesmen-20261217-2"


def kfg() -> dict:
    p = K.CONFIG / "narasi.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else {"aktif": False}


def pedoman() -> str:
    c = kfg()
    p = K.CONFIG.parent / c.get("pedoman_gaya", "config/gaya_narasi.md")
    teks = p.read_text(encoding="utf-8") if p.exists() else ""
    return "\n".join(b for b in teks.splitlines() if not b.startswith("# "))


def _norm(tok: str) -> str:
    return tok.strip(".").replace(".", "")  # 18.441 -> 18441; 5,47 tetap


def angka_di(teks: str) -> set[str]:
    return {_norm(t) for t in POLA_ANGKA.findall(teks) if _norm(t)}


def sidik(fakta: str) -> str:
    aturan = json.dumps(kfg(), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((VERSI_NARASI + pedoman() + aturan + fakta).encode("utf-8")).hexdigest()[:16]


def periksa(hasil: dict, fakta: str) -> list[str]:
    """Kembalikan daftar masalah; kosong berarti lolos."""
    masalah = []
    if not isinstance(hasil, dict):
        return ["keluaran bukan objek JSON"]
    h, d, t = hasil.get("headline"), hasil.get("deck"), hasil.get("tiga")
    if not (isinstance(h, str) and h.strip() and isinstance(d, str) and d.strip()):
        masalah.append("headline/deck kosong")
    if not (isinstance(t, list) and len(t) == 3 and all(isinstance(x, str) and x.strip() for x in t)):
        masalah.append("'tiga' harus 3 kalimat")
        t = []
    c = kfg().get("panjang", {})
    for nama, teks, batas in [("headline", h, c.get("headline_kata", 16)),
                              ("deck", d, c.get("deck_kata", 42))]:
        if isinstance(teks, str) and len(teks.split()) > batas:
            masalah.append(f"{nama} terlalu panjang")
    if any(len(x.split()) > c.get("butir_kata", 48) for x in t):
        masalah.append("butir asesmen terlalu panjang")
    semua = " ".join([x for x in [h, d] + list(t) if isinstance(x, str)])
    # Tahun dan angka kecil juga harus ada di fakta. Angka yang kebetulan
    # tersedia tetap belum membuktikan hubungan negara/indikator yang benar.
    boleh = angka_di(fakta)
    asing = sorted(angka_di(semua) - boleh)
    if asing:
        masalah.append(f"angka tidak ada di fakta: {', '.join(asing[:6])}")
    if TERLARANG.search(semua):
        masalah.append(f"kata terlarang: {TERLARANG.search(semua).group(0)}")
    # Asesmen inti sudah diturunkan dari data. Model boleh merapikan bukti,
    # tetapi tidak boleh mengganti diagnosis dengan peringkat atau dugaan baru.
    for baris in fakta.splitlines():
        if baris.startswith("ACUAN_EDITORIAL_JSON="):
            acuan = json.loads(baris.split("=", 1)[1])
            if h != acuan["headline"]:
                masalah.append("pertahankan headline asesmen acuan")
            for i, (baru, dasar) in enumerate(zip(t, acuan["tiga"])):
                inti = re.split(r"(?<=[.!?])\s+", dasar, maxsplit=1)[0]
                if not baru.startswith(inti):
                    masalah.append(f"pertahankan kalimat inti asesmen {i + 1}")
            if re.search(r"poin persentase|poin persen", semua, re.I):
                masalah.append("singkat poin persentase menjadi pp")
            for pola in (r"risiko fiskal", r"ketidakpastian", r"belum berubah signifikan",
                         r"arus modal keluar", r"risk.off", r"volatilitas"):
                if re.search(pola, semua, re.I) and not re.search(pola, fakta, re.I):
                    masalah.append("konsep atau penilaian tambahan tidak didukung fakta")
    return masalah


class PenulisNarasi:
    def __init__(self, kunci: str | None, cache_path: Path | None = None):
        self.c = kfg()
        self.kunci = (kunci or "").strip().strip('"').strip("'") or None
        self.cache_path = cache_path
        self.cache = {}
        if cache_path and cache_path.exists():
            try:
                self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                self.cache = {}
        self.model = None
        self.log: list[dict] = []

    @property
    def aktif(self) -> bool:
        return bool(self.c.get("aktif")) and bool(self.kunci)

    # ---------------- API
    def _hdr(self):
        return {"Authorization": f"Bearer {self.kunci}", "Content-Type": "application/json"}

    def _pilih_model(self) -> list[str]:
        pilihan = self.c.get("model") or ["gpt-4o-mini"]
        pilihan = [pilihan] if isinstance(pilihan, str) else list(pilihan)
        try:
            r = requests.get(f"{API}/models", headers=self._hdr(), timeout=30)
            if r.status_code == 200:
                ada = {m["id"] for m in r.json().get("data", [])}
                urut = [m for m in pilihan if m in ada]
                if not urut:
                    urut = sorted([m for m in ada if m.startswith("gpt") and "mini" in m and "audio" not in m
                                   and "realtime" not in m and "search" not in m and "transcribe" not in m and "tts" not in m],
                                  reverse=True)[:2]
                return urut or pilihan
        except requests.RequestException:
            pass
        return pilihan

    def _panggil(self, model: str, pesan: list[dict]) -> dict:
        badan = {"model": model, "messages": pesan, "response_format": {"type": "json_object"}}
        r = requests.post(f"{API}/chat/completions", headers=self._hdr(), json=badan,
                          timeout=self.c.get("batas_waktu_detik", 90))
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        isi = r.json()["choices"][0]["message"]["content"]
        return json.loads(isi)

    # ---------------- tulis
    def tulis(self, kode: str, fakta: str) -> tuple[dict | None, str]:
        """Kembalikan (narasi | None, keterangan)."""
        s = sidik(fakta)
        lama = self.cache.get(kode)
        if lama and lama.get("sidik") == s:
            if not periksa(lama.get("narasi"), fakta):
                return lama["narasi"], f"tersimpan ({lama.get('model')})"
        if not self.aktif:
            return None, "kunci OPENAI_API_KEY belum dipasang" if self.c.get("aktif") else "narasi AI dinonaktifkan"
        p = self.c.get("panjang", {})
        sistem = pedoman() + (
            "\n\n## Format keluaran\nBalas HANYA objek JSON: "
            '{"headline": "...", "deck": "...", "tiga": ["...", "...", "..."]}.\n'
            f"- headline: asesmen utama tab, ≤ {p.get('headline_kata', 16)} kata; angka tidak wajib.\n"
            f"- deck: 1–2 kalimat ≤ {p.get('deck_kata', 45)} kata: bukti dan pembanding pendukung headline.\n"
            f"- tiga: tepat 3 string asesmen, masing-masing 1–2 kalimat ≤ {p.get('butir_kata', 48)} kata; "
            "setiap butir berawal inti analitis, lalu bukti terpilih; jangan mengulang deck.\n"
            "- Gunakan nol sampai dua besaran per butir. Tidak perlu memasukkan seluruh indikator.\n"
            "- Semua angka WAJIB disalin persis dari FAKTA beserta objek, satuan, periode, dan basisnya. "
            "Jangan menulis tahun atau angka lain. Jangan menyebut nilai yoy sebagai momentum.\n"
            "- Jika bukti tidak cukup untuk mekanisme, persempit asesmen. Jangan menambah sebab dari dugaan.\n"
            "- Pertahankan JSON tiga string; jangan gunakan objek atau judul terpisah di dalam array tiga.")
        sistem += ("\n- Jika ada ACUAN_EDITORIAL_JSON, salin headline dan kalimat pertama setiap butir "
                   "tepat seperti acuan. Kalimat bukti boleh dipadatkan tanpa menambah diagnosis, risiko, "
                   "atau hubungan baru. Gunakan pp, bukan poin persentase. Jangan menambah peringkat pada deck.")
        pesan = [{"role": "system", "content": sistem},
                 {"role": "user", "content": f"Tab: {kode}\n\nFAKTA:\n{fakta}"}]
        models = self.model and [self.model] or self._pilih_model()
        galat = ""
        for model in models:
            for i in range(int(self.c.get("percobaan", 2))):
                try:
                    hasil = self._panggil(model, pesan)
                except Exception as e:  # noqa: BLE001
                    galat = str(e)[:200]
                    if "model" in galat.lower() and ("not" in galat.lower() or "404" in galat):
                        break  # coba model berikutnya
                    time.sleep(3 * (i + 1))
                    continue
                m = periksa(hasil, fakta)
                if not m:
                    self.model = model
                    narasi = {"headline": hasil["headline"].strip(), "deck": hasil["deck"].strip(),
                              "tiga": [x.strip() for x in hasil["tiga"]]}
                    self.cache[kode] = {"sidik": s, "model": model, "narasi": narasi}
                    return narasi, f"baru ({model})"
                galat = "; ".join(m)
                pesan = pesan[:2] + [{"role": "assistant", "content": json.dumps(hasil, ensure_ascii=False)},
                                     {"role": "user", "content": f"Perbaiki: {galat}. Ikuti aturan dan salin angka persis dari FAKTA."}]
        return None, f"gagal, memakai kalimat otomatis: {galat}"

    def simpan(self):
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------ fakta dari tab
def _bersih(html_teks: str) -> str:
    return re.sub(r"<[^>]+>", "", html_teks or "")


def fakta_tab(t: dict) -> str:
    """Susun FAKTA dari isi tab yang sudah dihitung program (bukan dari model)."""
    b = [f"Pertanyaan tab: {t.get('judul', '')}",
         f"Angka utama: {t.get('m_label', '')} = {t.get('m_nilai', '')} ({_bersih(t.get('m_delta', ''))})",
         f"Asesmen dasar dari aturan data: {_bersih(t.get('headline', ''))}",
         f"Bukti utama: {t.get('deck', '')}",
         f"Peringkat rilis terakhir (periode dapat berbeda; bukan angka dunia): {t.get('sub', '')}"]
    if t.get("one"):
        b.append(f"Catatan utama: {t['one'].get('label', '')} {t['one'].get('angka', '')}{t['one'].get('satuan', '')}; {t['one'].get('makna', '')}")
    dn = t.get("donut", {})
    if dn:
        b.append(f"{dn.get('judul', '')}: " + ", ".join(f"{l} {int(v)}" for l, v, _ in dn.get("items", [])) + f" (dari {dn.get('sub', '')})")
    if t.get("baris"):
        b.append(f"{t.get('rk_judul', 'Peringkat')} [{t.get('unit', '')}]: " + "; ".join(
            f"{x['label']} {x['nilai']:.2f} ({x.get('ket', 'periode tidak tersedia')})".replace(".", ",")
            for x in t["baris"][:12]))
    for x in t.get("fakta_asal") or []:
        if x:
            b.append(f"Data/ringkasan terhitung: {x}")
    for x in t.get("tiga") or []:
        if x:
            b.append(f"Asesmen dasar (boleh dipadatkan, jangan naikkan kepastian): {x}")
    for n in t.get("alur_node") or []:
        b.append(f"Alur: {n['detail']}")
    if t.get("mv_data"):
        top = sorted([m for m in t["mv_data"] if m.get("nilai") == m.get("nilai")], key=lambda m: abs(m["nilai"]), reverse=True)[:5]
        b.append(f"{t.get('mv_judul', 'Pergerakan')}: " + "; ".join(
            f"{m['label']} {m['nilai']:+.2f}{t.get('mv_satuan', '')}".replace(".", ",") for m in top))
    acuan = {"headline": _bersih(t.get("headline", "")), "deck": t.get("deck", ""),
             "tiga": t.get("tiga") or []}
    return "\n".join(f"- {x}" for x in b if x) + "\nACUAN_EDITORIAL_JSON=" + json.dumps(acuan, ensure_ascii=False)
