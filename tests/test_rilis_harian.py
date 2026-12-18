"""Tanggal publikasi, akumulasi intrahari, batas kalender, dan klaim implikasi."""
import json
from datetime import datetime, timezone

import pandas as pd

from src import rilis_harian as R


NOW = "2026-12-18T03:00:00Z"  # pukul 10 WIB


def obs(nilai=2.5, periode="2026-11-01"):
    return pd.DataFrame([dict(negara_id="IDN", indikator_id="cpi_yoy", periode=pd.Timestamp(periode),
                              nilai=nilai, frekuensi="M")])


def data(kal=None, o=None):
    return dict(obs=obs() if o is None else o, meta=pd.DataFrame(), kalender=pd.DataFrame(kal or []),
                status=[], mode="te")


def event(kode="a", waktu="2026-12-17T18:00:00Z", nilai=0, **kw):
    e = dict(calendar_id=kode, negara_id="USA", indikator_id="cpi_mtm", tanggal_rilis_utc=waktu,
             aktual=nilai, sebelumnya=0.1, referensi="Nov 2026", acara="CPI MoM", satuan="%",
             presisi_waktu="0", konsensus=99, teforecast=88)
    e.update(kw)
    return e


def test_rilis_wib_nol_aktual_bukan_jadwal_atau_periode_referensi():
    D = data([event(), event("kemarin", "2026-12-17T16:59:59Z"),
              event("besok", "2026-12-18T18:00:00Z"), event("belum", "2026-12-18T02:00Z", None),
              event("estimasi", presisi_waktu=1.0)])
    v, s = R.siapkan(D, sekarang=NOW)
    assert len(v["rilis"]) == 1 and v["rilis"][0]["nilai"] == 0
    assert v["hari"] == "2026-12-18"
    text = R.html(v)
    assert "01:00 WIB" in text and "Nov 2026" in text
    assert "99" not in text and "ekspektasi" not in text
    assert v["deteksi"] == []  # pemuatan awal tidak menjadi rilis palsu
    json.dumps(s, allow_nan=False)


def test_akumulasi_deduplikasi_revisi_kalender_dan_pergantian_hari():
    v, s = R.siapkan(data([event()]), sekarang=NOW)
    v2, s2 = R.siapkan(data([event("b", "2026-12-18T04:00Z", 3)]), tersimpan=s,
                       sekarang="2026-12-18T06:00Z")
    assert len(v2["rilis"]) == 2
    v3, s3 = R.siapkan(data([event(nilai=0.2)]), tersimpan=s2, sekarang="2026-12-18T07:00Z")
    assert len(v3["rilis"]) == 2 and next(e for e in v3["rilis"] if e["id"] == "kal:a")["nilai"] == 0.2
    v4, _ = R.siapkan(data(), tersimpan=s3, sekarang="2026-12-18T18:00Z")
    assert v4["hari"] == "2026-12-19" and not v4["rilis"]


def test_deteksi_revisi_dan_backfill_tidak_disebut_rilis_resmi():
    lama = obs(2.5, "2026-10-01")
    D = data(o=pd.concat([obs(2.6, "2026-10-01"), obs(2.8), obs(9, "2020-01-01")], ignore_index=True))
    D["status"] = [dict(komponen="Kalender rilis", status="gagal", pesan="403")]
    v, s = R.siapkan(D, lama, sekarang=NOW)
    assert v["cakupan"] == "tidak_tersedia" and not v["rilis"]
    assert len(v["deteksi"]) == 1 and len(v["revisi"]) == 1
    text = R.html(v)
    assert "baru terdeteksi" in text and "bukan tanggal rilis resmi" in text
    assert "2,5 → 2,6" in text and "2020" not in text
    v2, _ = R.siapkan(D, D["obs"], tersimpan=s, sekarang="2026-12-18T04:00Z")
    assert R.sidik(v2) == R.sidik(v)


def test_waktu_deteksi_tidak_menggandakan_rilis_yang_sudah_terverifikasi():
    e = event(negara_id="IDN", indikator_id="cpi_yoy", nilai=2.8)
    v, _ = R.siapkan(data([e], o=obs(2.8)), obs(2.5, "2026-10-01"), sekarang=NOW)
    assert len(v["rilis"]) == 1 and not v["deteksi"]


def test_sumber_dan_html_di_escape_tautan_tak_aman_dibuang():
    v, _ = R.siapkan(data([event(acara="<script>alert(1)</script>", url_sumber="javascript:alert(1)")]), sekarang=NOW)
    text = R.html(v)
    assert "<script>" not in text and "javascript:" not in text
    assert "&lt;script&gt;" in text


def test_makna_pmi_bukan_pertumbuhan_dan_revisi_bukan_momentum():
    e = dict(indikator_id="pmi_mfg", negara_id="IDN", nilai=48, sebelumnya=47, jenis="rilis")
    pesan, impl = R.makna(e)
    assert "kontraksi" in pesan and "tidak mengukur persentase" in impl
    e.update(jenis="revisi")
    assert "direvisi" in R.makna(e)[0] and "bukan observasi" in R.makna(e)[0]


def test_ledger_demo_tidak_digunakan_untuk_sumber_aktual():
    D = data([event()])
    D["mode"] = "demo"
    _, s = R.siapkan(D, sekarang=NOW)
    v, _ = R.siapkan(data(), tersimpan=s, sekarang=NOW)
    assert not v["rilis"]


def test_ganti_hari_tetap_terbit_meski_data_tidak_berubah(tmp_path, monkeypatch):
    from pipeline import perbarui as P
    monkeypatch.setattr(P, "TERBIT", tmp_path / "terbit")
    monkeypatch.setattr(P, "SITE", tmp_path / "site")
    monkeypatch.setattr(P, "STATUS_F", tmp_path / "site" / "status.json")
    monkeypatch.setattr(P, "AKAR", tmp_path)
    monkeypatch.delenv("TE_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DEMO_SEED", raising=False)
    waktu = [datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr(P, "utc_now", lambda: waktu[0])
    assert P.jalankan(demo=True)["hasil_pemeriksaan_terakhir"] == "berhasil_terbit"
    waktu[0] = datetime(2026, 12, 18, 13, 0, tzinfo=timezone.utc)
    assert P.jalankan(demo=True)["hasil_pemeriksaan_terakhir"] == "berhasil_tanpa_perubahan"
    waktu[0] = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)
    st = P.jalankan(demo=True)
    assert st["hasil_pemeriksaan_terakhir"] == "berhasil_terbit"
    assert st["ringkasan_rilis"]["tanggal_wib"] == "2026-12-19"
    assert "19 Des 2026" in (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
