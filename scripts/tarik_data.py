"""Tarik ulang seluruh data TE ke cache + simpan snapshot dan tabel olahan (Rancangan §8, §10.5).

Cocok dijadwalkan (Windows Task Scheduler) agar arsip vintage kalender/pasar terkumpul sejak sistem berjalan.
  python scripts/tarik_data.py
Hasil: data/raw (cache JSON), data/snapshot (CSV per tarikan), data/olahan (tabel baku terbaru), data/log.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from src import konfigurasi as K  # noqa: E402
from src.sumber import muat_te  # noqa: E402


def main():
    sys.path.insert(0, str(K.AKAR))
    from buat_dashboard import baca_kunci
    d = muat_te(baca_kunci(None), paksa=True)
    olah = K.DATA / "olahan"
    olah.mkdir(parents=True, exist_ok=True)
    for nama in ["obs", "meta", "kalender", "pasar"]:
        df = d[nama]
        if isinstance(df, pd.DataFrame) and not df.empty:
            df.to_csv(olah / f"{nama}.csv", index=False, encoding="utf-8-sig")
            print(f"{nama:<9} {len(df):>7} baris")
    cap = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    (K.DATA / "log").mkdir(exist_ok=True)
    pd.DataFrame(d["status"] or [{"komponen": "semua", "status": "ok", "pesan": ""}]).to_csv(
        K.DATA / "log" / f"{cap}_status.csv", index=False, encoding="utf-8-sig")
    for s in d["status"]:
        print(f"[{s['status']}] {s['komponen']}: {s['pesan']}")


if __name__ == "__main__":
    main()
