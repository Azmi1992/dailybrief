"""Periksa dan perbaiki pustaka Python dashboard. Semua keluaran juga ditulis ke output/log_cek_pustaka.txt.

Dipanggil otomatis oleh berkas .bat bila impor gagal. Bisa juga manual:  python cek_pustaka.py
Langkah: (1) uji impor tiap pustaka di proses terpisah, (2) pasang yang belum ada,
(3) bila masih gagal — mis. sisa pemasangan yang terputus — pasang ulang paksa, (4) uji ulang.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime
from pathlib import Path

AKAR = Path(__file__).resolve().parent
(AKAR / "output").mkdir(exist_ok=True)
LOG = AKAR / "output" / "log_cek_pustaka.txt"
_f = open(LOG, "w", encoding="utf-8-sig")

# modul impor -> nama paket pip
MODUL = {"numpy": "numpy", "dateutil": "python-dateutil", "tzdata": "tzdata", "pandas": "pandas",
         "yaml": "pyyaml", "packaging": "packaging", "narwhals": "narwhals", "plotly": "plotly",
         "urllib3": "urllib3", "idna": "idna", "certifi": "certifi", "charset_normalizer": "charset_normalizer",
         "requests": "requests"}


def tulis(t: str = "") -> None:
    try:
        print(t, flush=True)
    except UnicodeEncodeError:
        print(t.encode("ascii", "replace").decode(), flush=True)
    _f.write(t + "\n")
    _f.flush()


def uji() -> dict[str, str]:
    """Kembalikan {modul: pesan galat} untuk modul yang gagal diimpor."""
    gagal = {}
    for m in MODUL:
        r = subprocess.run([sys.executable, "-c", f"import {m}"], capture_output=True, text=True)
        if r.returncode != 0:
            baris = [x for x in (r.stderr or "").strip().splitlines() if x.strip()]
            gagal[m] = baris[-1] if baris else f"kode keluar {r.returncode}"
    return gagal


def pip(args: list[str]) -> int:
    tulis(f"> python -m pip {' '.join(args)}")
    p = subprocess.Popen([sys.executable, "-m", "pip", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    for baris in p.stdout:
        tulis("  " + baris.rstrip())
    return p.wait()


def laporan(gagal: dict[str, str]) -> None:
    for m in MODUL:
        tulis(f"  {'GAGAL' if m in gagal else 'ok':<6} {m:<20} {gagal.get(m, '')}")


def main() -> int:
    tulis("=" * 72)
    tulis(f"CEK PUSTAKA — {datetime.now():%d %b %Y %H:%M:%S}")
    tulis(f"Python: {sys.executable} (versi {sys.version.split()[0]})")
    tulis("=" * 72)
    gagal = uji()
    tulis("Uji impor awal:")
    laporan(gagal)
    if not gagal:
        tulis("\nSemua pustaka siap.")
        return 0

    tulis("\nLangkah 1 — memasang paket yang belum ada (mohon tunggu, jangan tutup jendela)…")
    pip(["install", "-r", str(AKAR / "requirements.txt")])
    gagal = uji()
    if gagal:
        paket = sorted({MODUL[m] for m in gagal} | {"numpy", "pyyaml", "tzdata", "packaging", "python-dateutil"})
        tulis(f"\nLangkah 2 — masih gagal: {', '.join(gagal)}. Pasang ulang paksa: {', '.join(paket)}")
        pip(["install", "--force-reinstall", "--no-deps", *paket])
        gagal = uji()

    tulis("\nUji impor akhir:")
    laporan(gagal)
    if gagal:
        tulis("\nMASIH GAGAL. Kirim kata 'baca' ke Claude — log ini akan dibaca langsung dari folder output.")
        return 1
    tulis("\nSemua pustaka siap.")
    return 0


if __name__ == "__main__":
    kode = main()
    _f.close()
    sys.exit(kode)
