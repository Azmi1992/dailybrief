"""Uji alur pembaruan otomatis: terbit, tanpa perubahan, gagal sumber, gagal validasi, pemulihan halaman."""
import json

import pytest

from pipeline import perbarui as P


@pytest.fixture()
def lokasi(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "TERBIT", tmp_path / "terbit")
    monkeypatch.setattr(P, "SITE", tmp_path / "site")
    monkeypatch.setattr(P, "STATUS_F", tmp_path / "site" / "status.json")
    monkeypatch.setattr(P, "AKAR", tmp_path)
    monkeypatch.delenv("TE_API_KEY", raising=False)
    monkeypatch.delenv("DEMO_SEED", raising=False)
    return tmp_path


def test_alur_lengkap(lokasi, monkeypatch):
    st = P.jalankan(demo=True, pemicu="schedule")
    assert st["hasil_pemeriksaan_terakhir"] == "berhasil_terbit"
    html1 = (lokasi / "site" / "index.html").read_text(encoding="utf-8")
    per1 = st["periode_data_terbaru"]
    ok1 = st["waktu_pembaruan_berhasil"]

    st = P.jalankan(demo=True, pemicu="schedule")          # data sama -> tanpa perubahan
    assert st["hasil_pemeriksaan_terakhir"] == "berhasil_tanpa_perubahan"
    assert st["periode_data_terbaru"] == per1                # label periode tidak berubah
    assert st["waktu_pembaruan_berhasil"] == ok1             # waktu berhasil tidak berubah
    assert (lokasi / "site" / "index.html").read_text(encoding="utf-8") == html1

    st = P.jalankan(demo=False, pemicu="schedule")         # tanpa kunci -> gagal sumber
    assert st["hasil_pemeriksaan_terakhir"] == "gagal_sumber" and st["gagal_beruntun"] == 1
    assert (lokasi / "site" / "index.html").read_text(encoding="utf-8") == html1   # hasil valid dipertahankan
    assert st["waktu_pembaruan_berhasil"] == ok1 and st["kegagalan_terbuka"]
    s = json.loads((lokasi / "site" / "status.json").read_text(encoding="utf-8"))
    assert s["waktu_pemeriksaan_terakhir"] != s["waktu_pembaruan_berhasil"]

    monkeypatch.setenv("DEMO_SEED", "9")                     # data acak lain -> periode mundur -> gagal validasi
    st = P.jalankan(demo=True, pemicu="schedule")
    assert st["hasil_pemeriksaan_terakhir"] == "gagal_validasi" and st["gagal_beruntun"] == 2
    assert (lokasi / "site" / "index.html").read_text(encoding="utf-8") == html1

    (lokasi / "site" / "index.html").unlink()               # runner baru tanpa cache: halaman disusun ulang
    monkeypatch.delenv("DEMO_SEED")
    st = P.jalankan(demo=False, pemicu="schedule")
    assert (lokasi / "site" / "index.html").exists() and st["hasil_pemeriksaan_terakhir"] == "gagal_sumber"


def test_perubahan_editorial_terbit_meski_data_tetap(lokasi, monkeypatch):
    monkeypatch.setattr(P, "sidik_editorial", lambda: "gaya-awal")
    st = P.jalankan(demo=True)
    assert st["sidik_editorial"] == "gaya-awal"
    st = P.jalankan(demo=True)
    assert st["hasil_pemeriksaan_terakhir"] == "berhasil_tanpa_perubahan"
    monkeypatch.setattr(P, "sidik_editorial", lambda: "gaya-baru")
    st = P.jalankan(demo=True)
    assert st["hasil_pemeriksaan_terakhir"] == "berhasil_terbit"
    assert st["sidik_editorial"] == "gaya-baru"
    halaman = (lokasi / "site" / "status.html").read_text(encoding="utf-8")
    assert "Status narasi per tab" in halaman and "Asesmen otomatis dari data" in halaman
