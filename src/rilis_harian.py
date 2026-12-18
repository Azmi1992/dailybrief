"""Ringkasan rilis berdasarkan tanggal publikasi WIB, bukan periode observasi.

Kalender TE: Date = waktu rilis UTC; DateSpan=1 = waktu perkiraan.
Previous sudah mencakup revisi; Revised adalah angka SEBELUM revisi.
https://docs.tradingeconomics.com/economic_calendar/schema/
Perubahan historis tanpa kalender hanya disebut baru terdeteksi.
Tidak memakai harga pasar atau konsensus terkini sebagai bukti kejutan rilis.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlsplit

import pandas as pd

from . import konfigurasi as K

WIB = timezone(pd.Timedelta(hours=7))
BULAN = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()


def _waktu(x):
    return pd.to_datetime(x, utc=True, errors="coerce")


def _teks(x):
    return "" if x is None or pd.isna(x) else str(x).strip()


def _angka(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".").replace(",", "_").replace(".", ",").replace("_", ".")


def _tanggal(t):
    return f"{t.day} {BULAN[t.month-1]} {t.year}"


def _url(x):
    x = _teks(x)
    return x if urlsplit(x).scheme in ("http", "https") and urlsplit(x).netloc else ""


def _periode(t, f):
    if f == "Q":
        return f"TW {(t.month-1)//3+1} {t.year}"
    if f == "A":
        return str(t.year)
    return f"{BULAN[t.month-1]} {t.year}" if f == "M" else _tanggal(t)


def makna(e):
    """Diagnosis dari satu rilis; implikasi berupa saluran bersyarat, bukan prediksi."""
    i, n, v, p = e["indikator_id"], e["negara_id"], e["nilai"], e.get("sebelumnya")
    d = None if p is None else v-p
    arah = "meningkat" if d is not None and d > 0 else "menurun" if d is not None and d < 0 else "tidak berubah"
    if e["jenis"] == "revisi":
        return ("Angka periode yang sama direvisi; ini bukan observasi periode baru.",
                "Pembacaan tren perlu memakai angka revisi. Perubahan ini belum menunjukkan perkembangan ekonomi hari ini.")
    if i in ("cpi_yoy", "core_yoy", "cpi_mtm", "ppi_yoy"):
        ob = "Harga produsen" if i == "ppi_yoy" else "Harga konsumen"
        basis = "bulanan" if i == "cpi_mtm" else "tahunan"
        pesan = (f"{ob} turun secara {basis}." if v < 0 else f"Laju kenaikan {ob.lower()} {arah}." if d is not None
                 else f"{ob} meningkat secara {basis}." if v > 0 else f"{ob} tidak berubah secara {basis}.")
        if n == "IDN":
            impl = ("Pass-through biaya produsen ke harga konsumen bergantung pada permintaan dan margin usaha." if i == "ppi_yoy"
                    else "Perubahan inflasi memengaruhi daya beli dan ruang kebijakan moneter; respons suku bunga tetap bergantung pada prospek inflasi dan stabilitas rupiah.")
        elif n == "USA":
            impl = "Relevan bagi prospek suku bunga AS dan biaya pendanaan global. Dampaknya pada rupiah dan SBN bergantung pada respons kebijakan serta premi risiko."
        else:
            impl = "Relevan bagi biaya input impor dan arah kebijakan moneter negara asal; dampaknya ke Indonesia bergantung pada komposisi impor serta kurs."
        return pesan, impl
    if i == "policy":
        pesan = f"Suku bunga kebijakan {arah}." if d is not None else "Rilis menetapkan tingkat suku bunga kebijakan terbaru."
        impl = ("Transmisi ke bunga kredit dan investasi bergantung pada likuiditas, risiko kredit, dan permintaan pembiayaan." if n == "IDN"
                else "Perubahan imbal hasil relatif dapat memengaruhi arus modal dan biaya pendanaan Indonesia; arah akhirnya juga bergantung pada premi risiko dan kurs.")
        return pesan, impl
    if i in ("pmi_mfg", "pmi_svc"):
        pesan = ("Survei menunjukkan ekspansi aktivitas." if v > 50 else "Survei menunjukkan kontraksi aktivitas." if v < 50
                 else "Indeks berada pada ambang antara ekspansi dan kontraksi.")
        impl = ("Menambah informasi mengenai kondisi produksi domestik; indeks ini tidak mengukur persentase pertumbuhan output atau penyerapan tenaga kerja." if n == "IDN"
                else "Relevan bagi prospek permintaan mitra dagang. Peluang ekspor Indonesia tetap bergantung pada jenis barang yang dibutuhkan dan keterkaitan rantai pasok.")
        return pesan, impl
    if i in ("gdp_yoy", "gdp_qoq", "ip_yoy", "rs_yoy", "exp_yoy"):
        ob = {"gdp_yoy": "PDB riil", "gdp_qoq": "PDB riil", "ip_yoy": "Produksi industri",
              "rs_yoy": "Penjualan ritel", "exp_yoy": "Nilai ekspor"}[i]
        pesan = f"{ob} {'tumbuh' if v > 0 else 'terkontraksi' if v < 0 else 'tidak berubah'}."
        if d is not None:
            pesan += f" Laju perubahannya {arah} dibanding periode sebelumnya."
        if i == "exp_yoy":
            impl = "Nilai ekspor dipengaruhi volume, harga, dan kurs; kenaikannya belum membuktikan peningkatan volume produksi."
        elif n == "IDN":
            impl = "Menambah informasi mengenai permintaan dan kapasitas produksi domestik; implikasi investasi perlu dibaca bersama perkembangan pembiayaan dan ketenagakerjaan."
        else:
            impl = "Perubahan aktivitas mitra dagang dapat memengaruhi permintaan ekspor Indonesia, bergantung pada komposisi produk dan kebutuhan input produksinya."
        return pesan, impl
    if i == "unemp":
        pesan = (f"Tingkat pengangguran {arah}." if d is not None else "Rilis memperbarui kondisi pengangguran.")
        return pesan, ("Relevan bagi pendapatan rumah tangga dan konsumsi. Perubahannya perlu dibaca bersama partisipasi angkatan kerja; bukan ukuran langsung penciptaan lapangan kerja.")
    if i in ("biz_conf", "cons_conf"):
        pesan = f"Keyakinan {'usaha' if i == 'biz_conf' else 'konsumen'} {arah}." if d is not None else "Rilis memperbarui hasil survei keyakinan."
        return pesan, "Memberi informasi awal mengenai rencana belanja atau investasi; perubahan sentimen belum menjamin perubahan realisasi aktivitas."
    if i == "ca_gdp":
        return "Rilis memperbarui posisi transaksi berjalan.", "Relevan bagi kebutuhan pembiayaan eksternal; arah tekanan rupiah juga bergantung pada arus modal dan kondisi keuangan global."
    return ("Rilis memperbarui rasio utang pemerintah terhadap PDB.",
            "Menambah informasi mengenai kerentanan fiskal; rasio utang saja belum cukup untuk menilai risiko pembiayaan harian.")


def siapkan(D, lama_obs=None, tersimpan=None, sekarang=None, perubahan=None):
    now = _waktu(sekarang if sekarang is not None else datetime.now(timezone.utc))
    hari = now.tz_convert(WIB).date().isoformat()
    mode = D.get("mode", "te")
    state = copy.deepcopy(tersimpan or {})
    if state.get("mode") != mode:
        state = {}
    batas = now-pd.Timedelta(days=8)
    events = {e["id"]: e for e in state.get("events", [])
              if pd.notna(_waktu(e.get("terdeteksi_utc"))) and _waktu(e["terdeteksi_utc"]) >= batas}
    negara = K.negara().set_index("id")["nama"].to_dict()
    inds = K.indikator().set_index("id").to_dict("index")
    meta = {(r["negara_id"], r["indikator_id"]): r for r in D.get("meta", pd.DataFrame()).to_dict("records")}

    def dasar(n, i):
        m = meta.get((n, i), {})
        return {"negara_id": n, "negara": negara[n], "indikator_id": i, "indikator": inds[i]["nama"],
                "satuan": _teks(m.get("satuan_te")) or inds[i]["satuan"],
                "sumber": _teks(m.get("sumber_asal")) or "Trading Economics",
                "url": _url(m.get("url_sumber")), "terdeteksi_utc": now.isoformat()}

    kal = D.get("kalender", pd.DataFrame())
    gagal = any(str(s.get("komponen", "")).startswith("Kalender") and s.get("status") == "gagal"
                for s in D.get("status", []))
    cakupan = "sebagian" if gagal and not kal.empty else "tidak_tersedia" if gagal or kal.empty else "tersedia"
    for r in kal.to_dict("records"):
        n, i = r.get("negara_id"), r.get("indikator_id")
        t, v = _waktu(r.get("tanggal_rilis_utc")), _angka(r.get("aktual"))
        # Waktu perkiraan / kalender mendatang bukan bukti rilis hari ini.
        if (n not in negara or i not in inds or pd.isna(t) or v is None or t > now
                or t < batas or (mode != "demo" and _angka(r.get("presisi_waktu")) != 0)
                or _angka(r.get("presisi_waktu", 0)) == 1):
            continue
        kode = _teks(r.get("calendar_id")) or "|".join((n, i, t.isoformat(), _teks(r.get("acara"))))
        key = "kal:"+kode
        e = dasar(n, i)
        ref = _waktu(r.get("periode_referensi"))
        e.update(id=key, jenis="rilis", tanggal_utc=t.isoformat(), nilai=v,
                 sebelumnya=_angka(r.get("sebelumnya")), sebelum_revisi=_angka(r.get("revisi")),
                 referensi=(_teks(r.get("referensi")) or (_periode(ref, inds[i]["frekuensi"]) if pd.notna(ref) else "periode tidak dicantumkan sumber")),
                 acara=_teks(r.get("acara")) or inds[i]["nama"],
                 satuan=_teks(r.get("satuan")) or inds[i]["satuan"],
                 sumber=_teks(r.get("sumber")) or e["sumber"], url=_url(r.get("url_sumber")) or e["url"])
        if key in events:
            e["terdeteksi_utc"] = events[key]["terdeteksi_utc"]
        events[key] = e

    obs = D["obs"]
    if lama_obs is not None and not lama_obs.empty:
        if perubahan is None:
            from pipeline.validasi import bandingkan
            perubahan = bandingkan(lama_obs, obs)
        revisi, baru = perubahan
        akhir_lama = lama_obs.groupby(["negara_id", "indikator_id"])["periode"].max()
        seri = {(n, i): s.sort_values("periode") for (n, i), s in obs.groupby(["negara_id", "indikator_id"])}
        for jenis, df in (("deteksi", baru), ("revisi", revisi)):
            for r in df.to_dict("records"):
                n, i, p = r["negara_id"], r["indikator_id"], pd.Timestamp(r["periode"])
                if n not in negara or i not in inds:
                    continue
                if jenis == "deteksi" and ((n, i) not in akhir_lama or p <= akhir_lama[(n, i)]):
                    continue  # seri baru / backfill historis bukan rilis baru
                v = _angka(r.get("nilai_baru", r.get("nilai")))
                if v is None:
                    continue
                e = dasar(n, i)
                s = seri[(n, i)]
                sebelum = s[s["periode"] < p]
                f = _teks(s.iloc[-1].get("frekuensi")) or inds[i]["frekuensi"]
                key = "|".join((jenis, hari, n, i, p.isoformat(), str(v)))
                e.update(id=key, jenis=jenis, tanggal_utc=now.isoformat(), nilai=v,
                         sebelumnya=(_angka(sebelum.iloc[-1]["nilai"]) if len(sebelum) else None),
                         nilai_lama=_angka(r.get("nilai_lama")), referensi=_periode(p, f), periode=p.isoformat(),
                         acara=inds[i]["nama"])
                if key not in events:
                    events[key] = e

    state = {"versi": 1, "mode": mode, "events": sorted(events.values(), key=lambda e: e["id"])}
    # Batasi tampilan ke hari WIB terkait; ledger menyimpan rilis hari itu antar-pembaruan.
    kini = [e for e in state["events"] if _waktu(e["tanggal_utc"]).tz_convert(WIB).date().isoformat() == hari]
    rilis = [e for e in kini if e["jenis"] == "rilis"]
    sama = {(e["negara_id"], e["indikator_id"]) for e in rilis}
    deteksi = [e for e in kini if e["jenis"] == "deteksi" and (e["negara_id"], e["indikator_id"]) not in sama]
    # Satu observasi terbaru per seri; observasi sebelumnya bukan berita baru terpisah.
    unik = {}
    for e in sorted(deteksi, key=lambda x: x.get("periode", "")):
        unik[(e["negara_id"], e["indikator_id"])] = e
    prioritas = {"IDN": 0, "USA": 1, "CHN": 2, "EA": 3}
    def urut(e):
        return (prioritas.get(e["negara_id"], 4), -_waktu(e["tanggal_utc"]).timestamp(), e["indikator"])
    view = {"hari": hari, "cakupan": cakupan, "rilis": sorted(rilis, key=urut),
            "deteksi": sorted(unik.values(), key=urut), "revisi": [e for e in kini if e["jenis"] == "revisi"],
            "mode": mode}
    return view, state


def sidik(view):
    return hashlib.sha256(json.dumps(view, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def html(view):
    h = escape
    t = pd.Timestamp(view["hari"])
    rilis, deteksi, revisi = (view.get(k, []) for k in ("rilis", "deteksi", "revisi"))
    ket = {"tersedia": "Tanggal rilis mengikuti kalender Trading Economics.",
           "sebagian": "Akses kalender rilis belum lengkap; sebagian rilis mungkin belum tercakup.",
           "tidak_tersedia": "Kalender rilis belum tersedia dari sumber; tanggal publikasi belum dapat diverifikasi."}[view["cakupan"]]

    def kartu(e):
        tm = _waktu(e["tanggal_utc"]).tz_convert(WIB)
        bukti = f"{_fmt(e['nilai'])} {e['satuan']}".strip()
        p = e.get("sebelumnya")
        if e["jenis"] == "revisi":
            bukti = f"{_fmt(e['nilai_lama'])} → {bukti}"
        elif p is not None:
            bukti += f" · sebelumnya {_fmt(p)} {e['satuan']}"
            if e.get("sebelum_revisi") is not None:
                bukti += " (angka sebelumnya telah direvisi)"
        pesan, impl = makna(e)
        src = h(e["sumber"])
        if _url(e.get("url")):
            src = f'<a href="{h(e["url"], quote=True)}" target="_blank" rel="noopener noreferrer">{src}</a>'
        label = "Rilis" if e["jenis"] == "rilis" else "Terdeteksi"
        return (f'<article class="rh-card"><div class="rh-country">{h(e["negara"])} <span>{label} {tm:%H:%M} WIB</span></div>'
                f'<h3>{h(e["acara"])}</h3><div class="rh-number">{h(bukti)}</div>'
                f'<div class="rh-ref">Periode: {h(e["referensi"])}</div><p class="rh-finding">{h(pesan)}</p>'
                f'<p class="rh-impl"><b>Implikasi bagi Indonesia</b>{h(impl)}</p><div class="rh-source">{src}</div></article>')

    def kumpulan(es):
        out = '<div class="rh-grid">'+"".join(kartu(e) for e in es[:3])+"</div>"
        if len(es) > 3:
            out += f'<details class="rh-more"><summary>Lihat {len(es)-3} rilis/perubahan lainnya</summary><div class="rh-grid">'+"".join(kartu(e) for e in es[3:])+"</div></details>"
        return out

    if rilis:
        isi = kumpulan(rilis)
    else:
        isi = '<p class="rh-empty">Belum ada rilis hari ini yang terverifikasi dalam cakupan pemantauan.</p>'
    if deteksi:
        isi += (f'<div class="rh-sub">Perubahan data yang baru terdeteksi · {len(deteksi)} seri</div>'
                '<p class="rh-note">Waktu deteksi merupakan waktu perubahan ditemukan oleh dashboard, bukan tanggal rilis resmi.</p>')
        if rilis:
            isi += '<details class="rh-more"><summary>Lihat perubahan data yang terdeteksi</summary>'+kumpulan(deteksi)+'</details>'
        else:
            isi += kumpulan(deteksi)
    if revisi:
        isi += f'<details class="rh-more"><summary>Revisi data periode lama · {len(revisi)} pembaruan angka</summary><div class="rh-grid">'+"".join(kartu(e) for e in revisi)+"</div></details>"
    return (f'<section class="rh" aria-labelledby="rh-title"><div class="rh-head"><div><div class="rh-eyebrow">RINGKASAN HARIAN</div>'
            f'<h2 id="rh-title">Rilis hari ini dan implikasinya</h2></div><div class="rh-date">{_tanggal(t)} · WIB</div></div>'
            f'<p class="rh-note">{h(ket)} Hanya indikator dan negara/kawasan yang dipantau.</p>{isi}'
            '<div class="rh-foot">Harga pasar disajikan terpisah pada tab Keuangan &amp; Risiko. Implikasi menjelaskan saluran ekonomi, bukan prediksi respons pasar.</div></section>')


CSS = """
.rh{margin:0 0 26px;padding:22px;border:1px solid #294359;border-top:3px solid #38BDF8;border-radius:12px;background:linear-gradient(120deg,#112333,#111827)}
.rh-head{display:flex;justify-content:space-between;align-items:center;gap:12px}.rh-eyebrow{color:#38BDF8;font-size:10px;letter-spacing:.15em;font-weight:700}
.rh h2{font:700 24px 'Space Grotesk',Inter,sans-serif;margin:6px 0;color:#F1F5F9}.rh-date{font-size:12px;color:#CBD5E1;white-space:nowrap}
.rh-note{font-size:11px;line-height:1.6;color:#94A3B8;margin:8px 0 15px}.rh-empty{font-size:14px;color:#CBD5E1;padding:12px 0;margin:0}
.rh-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.rh-card{padding:17px;background:#0D1622;border:1px solid #26384A;border-radius:9px;min-width:0}
.rh-country{color:#38BDF8;font-size:12px;font-weight:700;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}.rh-country span{color:#94A3B8;font-size:10px;font-weight:400}
.rh h3{font:600 15px Inter,sans-serif;margin:11px 0 8px;color:#F1F5F9;line-height:1.4}.rh-number{color:#FBBF24;font-size:15px;font-weight:700;line-height:1.5}
.rh-ref{font-size:10px;color:#94A3B8;margin:5px 0 11px}.rh-finding{font-size:13px;line-height:1.6;color:#E2E8F0;margin:8px 0}
.rh-impl{font-size:12px;line-height:1.6;color:#CBD5E1;border-top:1px solid #26384A;padding-top:10px;margin:10px 0}.rh-impl b{display:block;color:#94A3B8;font-size:10px;letter-spacing:.03em;margin-bottom:4px;text-transform:uppercase}
.rh-source,.rh-source a{font-size:10px;color:#64748B}.rh-source a:hover{color:#38BDF8}.rh-sub{font-size:13px;font-weight:600;color:#FBBF24;margin:18px 0 0}
.rh-more{margin-top:13px}.rh-more summary{color:#38BDF8;font-size:12px;cursor:pointer;margin-bottom:10px}.rh-foot{border-top:1px solid #26384A;margin-top:16px;padding-top:10px;font-size:10px;color:#94A3B8;line-height:1.6}
@media(max-width:1000px){.rh-grid{grid-template-columns:1fr 1fr}}@media(max-width:640px){.rh{padding:16px}.rh-head{align-items:flex-start;flex-direction:column}.rh h2{font-size:21px}.rh-grid{grid-template-columns:1fr}}
"""
