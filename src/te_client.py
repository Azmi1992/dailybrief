"""Klien Trading Economics (TE) dengan cache dan arsip snapshot.

Prinsip (Rancangan §1, §8):
- TE adalah saluran data, bukan metodologi. Sumber asal (Source/SourceURL) ikut disimpan.
- Setiap tarikan menyimpan waktu pengambilan (UTC). LastUpdate vendor ≠ waktu rilis awal.
- Snapshot disimpan apa adanya per tarikan, sehingga vintage konsensus/aktual mulai
  terkumpul sejak sistem berjalan. Snapshot TIDAK dipakai merekonstruksi masa lalu.
- Kunci API tidak pernah ditulis ke log, cache, atau nama berkas.

Endpoint yang dipakai (lihat docs.tradingeconomics.com):
  /country/{negara}                                   ringkasan indikator per negara
  /historical/country/{negara}/indicator/{kategori}   seri historis
  /calendar/country/{negara}/{d1}/{d2}                kalender rilis (Actual, Forecast, TEForecast)
  /markets/{bonds|currency|index|commodities}         ringkasan pasar
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

from .konfigurasi import DATA

BASIS_URL = "https://api.tradingeconomics.com"
KUNCI_TAMU = "guest:guest"
log = logging.getLogger("te_client")


class TEError(RuntimeError):
    """Kegagalan akses TE yang harus tampil sebagai status, bukan angka nol."""


def bersihkan_kunci(teks: str | None) -> str | None:
    """Ambil kunci dari teks bebas: abaikan baris komentar/kosong, 'TE_API_KEY=', tanda kutip, dan spasi.
    Berguna bila isi berkas kunci_te.txt.contoh ditempel utuh ke GitHub Secret."""
    if not teks:
        return None
    calon = []
    for baris in str(teks).replace("\r", "\n").split("\n"):
        b = baris.strip().strip('"').strip("'").strip()
        if not b or b.startswith("#"):
            continue
        if b.upper().startswith("TE_API_KEY"):
            b = b.split("=", 1)[-1].strip().strip('"').strip("'")
        if b and b != "isi_kunci_anda_di_sini":
            calon.append(b.replace(" ", ""))
    berformat = [c for c in calon if ":" in c]
    return (berformat or calon or [None])[0]


def kunci_dari_lingkungan() -> str | None:
    return bersihkan_kunci(os.environ.get("TE_API_KEY"))


def _sekarang_utc() -> datetime:
    return datetime.now(timezone.utc)


class TEClient:
    def __init__(self, kunci: str | None = None, umur_cache_jam: float = 12,
                 folder_raw: Path | None = None, folder_snapshot: Path | None = None,
                 jeda_detik: float = 0.4):
        self.kunci = kunci or kunci_dari_lingkungan() or KUNCI_TAMU
        self.tamu = self.kunci == KUNCI_TAMU
        self.umur_cache = umur_cache_jam * 3600
        self.raw = folder_raw or DATA / "raw"
        self.snap = folder_snapshot or DATA / "snapshot"
        self.raw.mkdir(parents=True, exist_ok=True)
        self.snap.mkdir(parents=True, exist_ok=True)
        self.jeda = jeda_detik
        self.sesi = requests.Session()
        self.gagal_koneksi = 0
        self.ttl_pasar = 15 * 60
        self.ttl_kalender = 3600
        self.n_cache, self.n_baru = 0, 0
        self.cache_tertua = None  # waktu pengambilan tertua di antara data yang dipakai dari cache  # gagal koneksi beruntun; >= 3 -> hentikan agar tidak menunggu lama

    # ------------------------------------------------------------------ inti
    def _berkas_cache(self, jalur: str, params: dict) -> Path:
        kunci_cache = jalur + json.dumps(params, sort_keys=True)
        h = hashlib.sha1(kunci_cache.encode()).hexdigest()[:16]
        return self.raw / f"{h}.json"

    def get(self, jalur: str, params: dict | None = None, paksa: bool = False) -> tuple[list, str]:
        """Ambil JSON. Kembalikan (data, waktu_pengambilan_iso)."""
        params = dict(params or {})
        berkas = self._berkas_cache(jalur, params)
        umur = self.umur_cache
        if jalur.startswith("/historical") and getattr(self, "ttl_historis", None) is not None:
            umur = self.ttl_historis
        elif jalur.startswith("/country") and getattr(self, "ttl_katalog", None) is not None:
            umur = self.ttl_katalog
        if jalur.startswith("/markets"):
            umur = min(umur, self.ttl_pasar)
        elif jalur.startswith("/calendar"):
            umur = min(umur, self.ttl_kalender)
        if berkas.exists() and not paksa and time.time() - berkas.stat().st_mtime < umur:
            isi = json.loads(berkas.read_text(encoding="utf-8"))
            self.n_cache += 1
            if self.cache_tertua is None or isi["diambil"] < self.cache_tertua:
                self.cache_tertua = isi["diambil"]
            return isi["data"], isi["diambil"]

        if self.gagal_koneksi >= 3:
            raise TEError(f"{jalur}: dilewati — koneksi ke Trading Economics gagal berulang "
                          "(periksa internet/proxy kantor).")
        url = BASIS_URL + jalur
        q = {**params, "c": self.kunci, "f": "json"}
        terakhir = None
        for percobaan in range(3):
            try:
                r = self.sesi.get(url, params=q, timeout=30)
                if r.status_code == 200:
                    data = r.json()
                    if isinstance(data, dict):  # TE kadang mengembalikan objek pesan
                        data = [data]
                    diambil = _sekarang_utc().isoformat(timespec="seconds")
                    berkas.write_text(json.dumps({"jalur": jalur, "params": params,
                                                  "diambil": diambil, "data": data}),
                                      encoding="utf-8")
                    time.sleep(self.jeda)
                    self.gagal_koneksi = 0
                    self.n_baru += 1
                    return data, diambil
                if r.status_code in (401, 403):
                    raise TEError(f"Akses ditolak ({r.status_code}) untuk {jalur.split('/')[1]}. "
                                  "Periksa kunci API atau paket langganan.")
                if r.status_code == 409 or r.status_code == 429:
                    time.sleep(2 * (percobaan + 1))
                    terakhir = f"Batas permintaan tercapai ({r.status_code})"
                    continue
                terakhir = f"HTTP {r.status_code}: {r.text[:120]}"
            except requests.RequestException as e:
                terakhir = f"Koneksi gagal: {type(e).__name__}"
                if percobaan == 2:
                    self.gagal_koneksi += 1
                else:
                    time.sleep(1 + percobaan)
        # gagal: pakai cache lama bila ada, dengan penanda
        if berkas.exists():
            isi = json.loads(berkas.read_text(encoding="utf-8"))
            log.warning("Memakai cache lama untuk %s (%s)", jalur, terakhir)
            return isi["data"], isi["diambil"] + " (cache lama)"
        raise TEError(f"{jalur}: {terakhir}")

    def simpan_snapshot(self, df: pd.DataFrame, jenis: str) -> Path | None:
        if df is None or df.empty:
            return None
        cap = _sekarang_utc().strftime("%Y%m%dT%H%MZ")
        p = self.snap / f"{cap}_{jenis}.csv"
        df.to_csv(p, index=False, encoding="utf-8")
        return p

    # ---------------------------------------------------------- endpoint
    def ringkasan_negara(self, te_nama: str) -> pd.DataFrame:
        data, diambil = self.get(f"/country/{quote(te_nama)}")
        df = pd.DataFrame(data)
        if not df.empty:
            df["diambil_utc"] = diambil
        return df

    def historis(self, te_nama_list: list[str], kategori: str, d1: str, paksa: bool = False) -> pd.DataFrame:
        negara = ",".join(quote(n) for n in te_nama_list)
        data, diambil = self.get(f"/historical/country/{negara}/indicator/{quote(kategori)}", {"d1": d1}, paksa=paksa)
        df = pd.DataFrame(data)
        if not df.empty:
            df["diambil_utc"] = diambil
        return df

    def kalender(self, te_nama_list: list[str], d1: str, d2: str) -> pd.DataFrame:
        negara = ",".join(quote(n) for n in te_nama_list)
        data, diambil = self.get(f"/calendar/country/{negara}/{d1}/{d2}")
        df = pd.DataFrame(data)
        if not df.empty:
            df["diambil_utc"] = diambil
        return df

    def pasar(self, endpoint: str) -> pd.DataFrame:
        data, diambil = self.get(f"/markets/{endpoint}")
        df = pd.DataFrame(data)
        if not df.empty:
            df["diambil_utc"] = diambil
        return df

    def pasar_historis(self, simbol: str, d1: str) -> pd.DataFrame:
        data, diambil = self.get(f"/markets/historical/{quote(simbol)}", {"d1": d1})
        df = pd.DataFrame(data)
        if not df.empty:
            df["diambil_utc"] = diambil
        return df
