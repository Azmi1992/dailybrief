"""DAILYBRIEF — ringkasan harian gaya editorial (adaptasi templat "DATA BRIEF — Edisi Pagi").

Struktur per tab (Makro · Komoditas · Pasar Keuangan):
  1. Sorotan utama: grafik batang berperingkat dengan garis acuan (pemimpin merah, Indonesia hijau toska).
  2. "The One Number": satu angka besar + garis tren + satu kalimat makna.
  3. Komposisi (donut): distribusi arah keputusan/pergerakan — hanya bila datanya nyata.
  4. Top movers: perubahan paling besar.
  5. Catatan kilat: dua kartu mini bergaya Chartr.
  6. Pita indikator kunci di bagian bawah.

Semua angka berasal dari data (Trading Economics); kalimat dibentuk otomatis dari angka, tanpa proyeksi.
Tidak memakai CDN: grafik dibuat dengan SVG/HTML, sehingga berkas tetap terbuka tanpa internet.
"""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np
import pandas as pd

from .infografis import Pasar, angka, bln, e, kfg_infografis, nilai_vs_usd, per
from .laporan_html import Konteks

PAPER, INK, VERM, TEAL, SLATE, RULE = "#F7F6F2", "#111827", "#DC2626", "#0F766E", "#64748B", "#E2E0D8"


# ============================================================ util data
def seri(k: Konteks, nid: str, iid: str, n: int = 12) -> pd.DataFrame:
    d = k.obs[(k.obs["negara_id"] == nid) & (k.obs["indikator_id"] == iid)].sort_values("periode")
    return d.tail(n)


def titik_pasar(r: dict | None, akhir: pd.Timestamp) -> list[tuple[pd.Timestamp, float]]:
    """Titik tren dari ringkasan pasar TE: setahun lalu, awal tahun, sebulan, seminggu, kemarin, terakhir."""
    if not r:
        return []
    akhir = pd.Timestamp(akhir).tz_localize(None) if pd.Timestamp(akhir).tzinfo else pd.Timestamp(akhir)
    calon = [(akhir - pd.DateOffset(years=1), r.get("lastYear")), (pd.Timestamp(akhir.year, 1, 1), r.get("startYear")),
             (akhir - pd.DateOffset(months=1), r.get("lastMonth")), (akhir - pd.Timedelta(days=7), r.get("lastWeek")),
             (akhir - pd.Timedelta(days=1), r.get("yesterday")), (akhir, r.get("last"))]
    return sorted([(t, float(v)) for t, v in calon if v is not None and pd.notna(v)], key=lambda x: x[0])


# ============================================================ SVG
def sparkline(titik, warna=VERM, gelap=False, w=280, h=56, area=True) -> str:
    """titik: list nilai atau list (waktu, nilai). Sumbu-x proporsional terhadap waktu bila waktu diberikan."""
    if not titik or len(titik) < 2:
        return "<div class='na'>Tren tidak tersedia</div>"
    if isinstance(titik[0], tuple):
        t0, t1 = titik[0][0], titik[-1][0]
        rentang = (t1 - t0).total_seconds() or 1
        xs = [(t - t0).total_seconds() / rentang for t, _ in titik]
        ys = [v for _, v in titik]
    else:
        xs = [i / (len(titik) - 1) for i in range(len(titik))]
        ys = list(titik)
    lo, hi = min(ys), max(ys)
    r = (hi - lo) or 1
    pad = 6
    c = [(pad + x * (w - 2 * pad), h - pad - (y - lo) / r * (h - 2 * pad)) for x, y in zip(xs, ys)]
    garis = " ".join(("M" if i == 0 else "L") + f" {x:.1f} {y:.1f}" for i, (x, y) in enumerate(c))
    luas = f"{garis} L {c[-1][0]:.1f} {h - pad} L {c[0][0]:.1f} {h - pad} Z"
    gid = f"g{abs(hash((tuple(ys), warna))) % 10**8}"
    isi = PAPER if gelap else "#fff"
    return (f"<svg viewBox='0 0 {w} {h}' class='spark' preserveAspectRatio='none'><defs><linearGradient id='{gid}' x1='0' y1='0' x2='0' y2='1'>"
            f"<stop offset='0%' stop-color='{warna}' stop-opacity='.35'/><stop offset='100%' stop-color='{warna}' stop-opacity='0'/>"
            f"</linearGradient></defs>{f'<path d={chr(39)}{luas}{chr(39)} fill={chr(39)}url(#{gid}){chr(39)}/>' if area else ''}"
            f"<path d='{garis}' fill='none' stroke='{warna}' stroke-width='2.2' stroke-linejoin='round' stroke-linecap='round'/>"
            f"<circle cx='{c[-1][0]:.1f}' cy='{c[-1][1]:.1f}' r='3.5' fill='{isi}' stroke='{warna}' stroke-width='2'/></svg>")


def mini_batang(nilai, warna, w=220, h=44) -> str:
    if not nilai or len(nilai) < 2:
        return "<div class='na'>Tren tidak tersedia</div>"
    lo, hi = min(nilai) - 0.08 * abs(min(nilai) or 1), max(nilai) * 1.0 + 1e-9
    r = (hi - lo) or 1
    bw = (w - 8) / len(nilai) - 4
    rect = []
    for i, v in enumerate(nilai):
        bh = max(4, (v - lo) / r * (h - 8))
        rect.append(f"<rect x='{4 + i * (bw + 4):.1f}' y='{h - 4 - bh:.1f}' width='{bw:.1f}' height='{bh:.1f}' rx='1' "
                    f"fill='{warna if i == len(nilai) - 1 else '#CBD5E1'}'/>")
    return f"<svg viewBox='0 0 {w} {h}' class='mini'>{''.join(rect)}</svg>"


def donut(items: list[tuple[str, float, str]], tengah_nilai: str, tengah_label: str) -> str:
    total = sum(v for _, v, _ in items) or 1
    R, C = 60, 2 * math.pi * 60
    off, seg = 0.0, []
    for _, v, warna in items:
        if v <= 0:
            continue
        panjang = C * v / total
        seg.append(f"<circle r='{R}' cx='80' cy='80' fill='none' stroke='{warna}' stroke-width='22' "
                   f"stroke-dasharray='{max(panjang - 2, 0.1):.2f} {C:.2f}' stroke-dashoffset='{-off:.2f}' transform='rotate(-90 80 80)'/>")
        off += panjang
    return (f"<div class='donut'><svg viewBox='0 0 160 160'>{''.join(seg)}</svg>"
            f"<div class='donut-c'><span class='dv'>{tengah_nilai}</span><span class='dl'>{e(tengah_label)}</span></div></div>")


def batang_peringkat(baris: list[dict], acuan: float | None, label_acuan: str, satuan: str = "%", d: int = 1) -> str:
    """baris: [{label, nilai, peran: pemimpin|indonesia|biasa}] — urut menurun, dengan garis acuan putus-putus."""
    baris = [b for b in baris if b["nilai"] is not None and pd.notna(b["nilai"])]
    if not baris:
        return "<div class='na'>Data tidak tersedia.</div>"
    nilai = [b["nilai"] for b in baris] + [0] + ([acuan] if acuan is not None else [])
    lo, hi = min(nilai), max(nilai)
    lo = lo - 0.18 * (hi - lo) if lo < 0 else 0
    hi = hi + 0.22 * (hi - lo or 1)
    x = lambda v: 100 * (v - lo) / ((hi - lo) or 1)  # noqa: E731
    warna = {"pemimpin": VERM, "indonesia": TEAL, "biasa": INK}
    out = []
    for b in baris:
        v = b["nilai"]
        a, z = sorted([x(0), x(v)])
        teks = f"{angka(v, d, True)}{satuan}"
        pos_teks = (f"left:calc({z:.2f}% + 6px)" if v >= 0 else f"right:calc({100 - a:.2f}% + 6px)")
        out.append(f"<div class='rk-b{' rk-id' if b['peran'] == 'indonesia' else ''}' title='{e(b.get('ket', ''))}'>"
                   f"<div class='rk-l'>{e(b['label'])}</div><div class='rk-t'>"
                   f"<div class='rk-x' style='left:{a:.2f}%;width:{max(z - a, 0.4):.2f}%;background:{warna[b['peran']]}'></div>"
                   f"<span class='rk-v' style='{pos_teks}'>{teks}</span></div></div>")
    garis = ""
    if acuan is not None:
        garis = (f"<div class='rk-acuan' style='left:calc(140px + (100% - 140px) * {x(acuan) / 100:.4f})'>"
                 f"<span>{e(label_acuan)}</span></div>")
    nol = f"<div class='rk-nol' style='left:calc(140px + (100% - 140px) * {x(0) / 100:.4f})'></div>" if lo < 0 else ""
    return f"<div class='rk'>{nol}{garis}{''.join(out)}</div>"


def movers(baris: list[dict], d=2, satuan="%") -> str:
    baris = [b for b in baris if b["nilai"] is not None and pd.notna(b["nilai"])]
    if not baris:
        return "<div class='na'>Data tidak tersedia.</div>"
    baris = sorted(baris, key=lambda b: abs(b["nilai"]), reverse=True)[:5]
    m = max(abs(b["nilai"]) for b in baris) or 1
    out = []
    for b in baris:
        naik = b["nilai"] > 0
        w_ = TEAL if naik else VERM
        if b.get("netral"):
            w_ = INK
        out.append(f"<div class='mv'><div class='mv-h'><span class='mv-n'>{e(b['label'])}</span>"
                   f"<span class='mv-v' style='color:{w_}'>{'▲' if naik else '▼'} {angka(b['nilai'], d, True)}{satuan}</span></div>"
                   f"<div class='mv-tr'><div style='width:{100 * abs(b['nilai']) / m:.0f}%;background:{w_}'></div></div></div>")
    return "".join(out)


def kartu_mini(tag, metrik, svg, kait) -> str:
    return (f"<article class='ms'><div class='ms-h'><span class='ms-t'>{e(tag)}</span><span class='ms-m'>{metrik}</span></div>"
            f"{svg}<p>{kait}</p></article>")


# ============================================================ isi tab
def _naik_turun(v, naik="naik", turun="turun", tetap="tetap"):
    return tetap if v is None or pd.isna(v) or abs(v) < 1e-9 else (naik if v > 0 else turun)


from . import transformasi as T  # noqa: E402


def _kartu_indonesia(k: Konteks, daftar: list[tuple[str, str, str]]) -> str:
    """Dua kartu mini dari seri Indonesia pertama yang tersedia (minimal 3 observasi)."""
    kartu = []
    for iid, tipe, tag in daftar:
        s2 = seri(k, "IDN", iid, 6)
        if len(s2) < 3 or len(kartu) >= 2:
            continue
        v, v0, f_ = s2["nilai"].iloc[-1], s2["nilai"].iloc[-2], s2["frekuensi"].iloc[-1]
        nama = k.INFO.loc[iid, "nama"]
        sat = "" if k.INFO.loc[iid, "satuan"] == "poin" else "%"
        kait = (f"{nama} Indonesia {angka(v, 1)}{sat} pada {per(s2['periode'].iloc[-1], f_)}, "
                f"{_naik_turun(v - v0)} dari {angka(v0, 1)}{sat}.")
        svg = sparkline(list(s2["nilai"]), TEAL, w=220, h=44, area=False) if tipe == "area" else mini_batang(list(s2["nilai"]), VERM)
        kartu.append(kartu_mini(tag, f"{angka(v, 1)}{sat}", svg, kait))
    return "".join(kartu)


def _peringkat(k: Konteks, iid: str) -> tuple[list[dict], float | None, list[str]]:
    g = k.RINGKAS[(k.RINGKAS["indikator_id"] == iid)].sort_values("nilai_terakhir", ascending=False)
    baris = [{"label": k.NAMA[r.negara_id], "nilai": r.nilai_terakhir,
              "peran": "indonesia" if r.negara_id == "IDN" else ("pemimpin" if i == 0 else "biasa"),
              "ket": per(r.periode_terakhir, r.frekuensi)} for i, r in enumerate(g.itertuples())]
    med = float(g["nilai_terakhir"].median()) if len(g) else None
    periode = sorted({per(r.periode_terakhir, r.frekuensi) for r in g.itertuples()})
    return baris, med, periode


def _kalimat_peringkat(baris, med, satuan="%") -> str:
    if len(baris) < 2:
        return ""
    pos = next((i + 1 for i, b in enumerate(baris) if b["label"] == "Indonesia"), None)
    idv = next((b["nilai"] for b in baris if b["label"] == "Indonesia"), None)
    t = (f"{baris[0]['label']} ({angka(baris[0]['nilai'], 1)}{satuan}) dan {baris[1]['label']} "
         f"({angka(baris[1]['nilai'], 1)}{satuan}) tertinggi")
    if pos:
        t += f"; Indonesia {angka(idv, 1)}{satuan} di peringkat ke-{pos} dari {len(baris)}"
    return t + (f". Garis putus-putus = median {len(baris)} ekonomi ({angka(med, 1)}{satuan}), berbobot sama — "
                "bukan angka dunia." if med is not None else ".")


# ------------------------------------------------------------------ Tab 1
def tab_siklus(k: Konteks, pas: Pasar) -> dict:
    """Pertanyaan: ekonomi mana yang menguat atau melemah, dan seberapa luas perubahannya?"""
    baris, med, periode = _peringkat(k, "gdp_yoy")
    ap = k.PAR["breadth"]["cakupan_minimum_persen"]

    # One Number: breadth momentum produksi industri (snapshot) + tren breadth periode sama
    snap = T.ringkas_breadth_snapshot(T.snapshot_terbaru(k.MOM, "ip_yoy", k.NEG), len(k.NEG))
    bt = T.breadth_periode_sama(k.MOM, "ip_yoy", k.NEG)
    bt = bt[bt["cakupan_persen"] >= ap].tail(12) if len(bt) else bt
    one = None
    if snap["n_layak"] and snap["cakupan_persen"] >= ap:
        sebelum = float(bt["breadth"].iloc[-2]) if len(bt) >= 2 else np.nan
        one = {"badge": f"{per(snap['periode_min'], 'M')} – {per(snap['periode_maks'], 'M')}",
               "angka": angka(snap["breadth"], 0), "satuan": "%",
               "delta": f"{snap['n_positif']} dari {snap['n_layak']} negara", "warna_delta": "#CBD5E1",
               "label": "Breadth momentum produksi industri (% negara membaik)",
               "rentang": "Breadth periode sama, 12 bulan", "spark": list(bt["breadth"]) if len(bt) >= 2 else [],
               "makna": (f"Momentum produksi industri membaik di {snap['n_positif']} dari {snap['n_layak']} negara "
                         f"yang datanya layak (cohort {snap['n_cohort']})"
                         + (f"; pada periode sama sebulan sebelumnya, breadth {angka(sebelum, 0)}%." if pd.notna(sebelum) else ".")
                         + " Mengukur keluasan, bukan laju pertumbuhan."),
               "sumber": "Sumber: Trading Economics; diolah (rata-rata 3 bulan vs 3 bulan sebelumnya)"}

    # Donut: ringkasan momentum per negara (baseline bobot sama per kelompok)
    rmn = T.ringkasan_momentum_negara(k.MOM_AKHIR, k.IND)
    r_ = rmn["ringkasan"]
    menguat, campur, melemah = int((r_ > 0).sum()), int((r_ == 0).sum()), int((r_ < 0).sum())
    kurang = len(k.NEG) - menguat - campur - melemah
    item = [("Menguat", menguat, TEAL), ("Campuran", campur, "#94A3B8"), ("Melemah", melemah, VERM)]
    dom = max(item, key=lambda x: x[1])
    dn = {"judul": "Ringkasan momentum per negara",
          "sub": (f"Distribusi {menguat + campur + melemah} negara (≥ 2 kelompok data: produksi, permintaan, survei, "
                  f"tenaga kerja)" + (f"; {kurang} negara datanya kurang" if kurang else "")),
          "items": item, "tengah": (f"{dom[1]}/{menguat + campur + melemah}", dom[0].lower()),
          "sumber": "Sumber: Trading Economics; diolah — baseline bobot sama, bukan probabilitas resesi"}

    m = k.MOM_AKHIR[k.MOM_AKHIR["indikator_id"] == "ip_yoy"].merge(
        k.RINGKAS[["negara_id", "indikator_id", "freshness"]], on=["negara_id", "indikator_id"])
    m = m[m["freshness"] == "terkini"]  # seri usang tidak ikut peringkat harian
    mv = [{"label": f"Produksi industri {k.NAMA[r.negara_id]}", "nilai": r.skor_arah} for r in m.itertuples()]
    return {"baris": baris, "acuan": med, "mv_data": mv, "mv_satuan": " pp",
            "kicker": "Tab 1 • Siklus Ekonomi", "unit": "PDB riil, % yoy (rilis terakhir)",
            "judul": "Ekonomi mana yang menguat, dan seberapa luas?",
            "sub": _kalimat_peringkat(baris, med), "hero": batang_peringkat(baris, med, f"Median {angka(med, 1)}%" if med is not None else ""),
            "sumber_hero": f"Sumber: badan statistik nasional via Trading Economics; periode {', '.join(periode)}",
            "legend": ("Tertinggi", "Indonesia", "Lainnya"), "one": one, "donut": dn,
            "mv_judul": "Perubahan Terbesar pada Momentum Produksi Industri",
            "mv_sub": "Rata-rata 3 bulan terakhir vs 3 bulan sebelumnya, poin persen (+ = membaik)",
            "movers": movers(mv, 2, " pp"),
            "mini": _kartu_indonesia(k, [("rs_yoy", "area", "Konsumsi"), ("cons_conf", "bar", "Keyakinan konsumen"),
                                         ("biz_conf", "bar", "Keyakinan bisnis"), ("unemp", "bar", "Tenaga kerja")])}


# ------------------------------------------------------------------ Tab 2
def tab_inflasi(k: Konteks, pas: Pasar) -> dict:
    """Pertanyaan: apakah tekanan harga mereda, dan bagaimana arah respons moneter?"""
    baris, med, periode = _peringkat(k, "cpi_yoy")
    s = seri(k, "IDN", "cpi_yoy", 12)
    one = None
    if len(s) >= 2:
        v, v0 = s["nilai"].iloc[-1], s["nilai"].iloc[-2]
        dlt = v - v0
        posisi = ("tertinggi" if v >= s["nilai"].max() else "terendah" if v <= s["nilai"].min() else None)
        one = {"badge": per(s["periode"].iloc[-1], "M"), "angka": angka(v, 2), "satuan": "%",
               "delta": f"{'▲' if dlt > 0 else '▼' if dlt < 0 else '●'} {angka(dlt, 2, True)} pp", "warna_delta": "#CBD5E1",
               "label": "Inflasi IHK Indonesia (% yoy)",
               "rentang": f"{per(s['periode'].iloc[0], 'M')} – {per(s['periode'].iloc[-1], 'M')}", "spark": list(s["nilai"]),
               "makna": (f"Inflasi {_naik_turun(dlt)} dari {angka(v0, 2)}% pada bulan sebelumnya"
                         + (f", {posisi} dalam {len(s)} bulan terakhir." if posisi else ".")),
               "sumber": "Sumber: BPS via Trading Economics"}
    batas = pd.Timestamp.today() - pd.DateOffset(months=6)
    hitung = {"Memangkas": 0, "Menahan": 0, "Menaikkan": 0}
    for nid in k.NEG:
        p = k.obs[(k.obs["negara_id"] == nid) & (k.obs["indikator_id"] == "policy")].sort_values("periode")
        if p.empty:
            continue
        dd = p.assign(d=p["nilai"].diff())
        dd = dd[(dd["d"].fillna(0) != 0) & (dd["periode"] >= batas)]
        hitung["Menahan" if dd.empty else ("Memangkas" if dd["d"].iloc[-1] < 0 else "Menaikkan")] += 1
    tot = sum(hitung.values())
    dom = max(hitung, key=hitung.get) if tot else "–"
    dn = {"judul": "Arah suku bunga kebijakan, 6 bulan terakhir",
          "sub": f"Distribusi {tot} bank sentral menurut penyesuaian terakhir teramati dalam enam bulan",
          "items": [("Memangkas", hitung["Memangkas"], TEAL), ("Menahan", hitung["Menahan"], "#94A3B8"),
                    ("Menaikkan", hitung["Menaikkan"], VERM)],
          "tengah": (f"{hitung.get(dom, 0)}/{tot}", dom.lower()),
          "sumber": "Sumber: bank sentral via Trading Economics; diolah"}
    cm = k.MOM_AKHIR[k.MOM_AKHIR["indikator_id"] == "cpi_yoy"].merge(
        k.RINGKAS[["negara_id", "indikator_id", "freshness"]], on=["negara_id", "indikator_id"])
    cm = cm[cm["freshness"] == "terkini"]
    mv = [{"label": f"Inflasi {k.NAMA[r.negara_id]}", "nilai": r.momentum, "netral": True} for r in cm.itertuples()]
    turun = int((cm["momentum"] < 0).sum())
    sub = _kalimat_peringkat(baris, med) + (f" Inflasi mereda di {turun} dari {len(cm)} ekonomi." if len(cm) else "")
    return {"baris": baris, "acuan": med, "mv_data": mv, "mv_satuan": " pp", "kebijakan": hitung,
            "kicker": "Tab 2 • Inflasi dan Kebijakan", "unit": "Inflasi umum, % yoy (rilis terakhir)",
            "judul": "Apakah tekanan harga mereda, dan ke mana arah suku bunga?", "sub": sub,
            "hero": batang_peringkat(baris, med, f"Median {angka(med, 1)}%" if med is not None else ""),
            "sumber_hero": f"Sumber: badan statistik nasional via Trading Economics; periode {', '.join(periode)}. "
                           "Definisi IHK berbeda antarnegara; warna bukan penilaian baik/buruk",
            "legend": ("Tertinggi", "Indonesia", "Lainnya"), "one": one, "donut": dn,
            "mv_judul": "Perubahan Tekanan Inflasi Antarnegara",
            "mv_sub": "Rata-rata 3 bulan terakhir vs 3 bulan sebelumnya (poin persen)",
            "movers": movers(mv, 2, " pp"),
            "mini": _kartu_indonesia(k, [("core_yoy", "area", "Inflasi inti"), ("ppi_yoy", "bar", "Harga produsen"),
                                         ("cpi_mtm", "bar", "Inflasi bulanan")])}


# ------------------------------------------------------------------ Tab 3
def tab_keuangan(k: Konteks, pas: Pasar, cfg: dict, t_akhir) -> dict:
    """Pertanyaan: apakah pembiayaan melonggar atau mengetat, dan dari mana tekanan global muncul?"""
    baris = []
    for s_ in cfg["mata_uang_kawasan"]:
        r = pas.ambil(s_)
        if r:
            baris.append({"label": s_.split(":")[0].replace("USD", ""), "nilai": nilai_vs_usd(s_, r["pct_m"]), "peran": "biasa",
                          "ket": f"{s_} {angka(r['last'], 2)}"})
    baris = sorted([b for b in baris if pd.notna(b["nilai"])], key=lambda b: b["nilai"], reverse=True)
    for i, b in enumerate(baris):
        b["peran"] = "indonesia" if b["label"] == "IDR" else ("pemimpin" if i == 0 else "biasa")
    pos = next((i + 1 for i, b in enumerate(baris) if b["label"] == "IDR"), None)
    sub = ""
    if baris:
        sub = (f"{baris[0]['label']} paling kuat ({angka(baris[0]['nilai'], 2, True)}%), {baris[-1]['label']} paling lemah "
               f"({angka(baris[-1]['nilai'], 2, True)}%)" + (f"; rupiah di peringkat ke-{pos} dari {len(baris)}" if pos else "")
               + " dalam sebulan. Konvensi: + = mata uang domestik menguat terhadap USD.")
    sbn = pas.ambil(cfg["indonesia"]["sbn10"])
    one = None
    if sbn:
        bps = 100 * sbn["ch_d"] if pd.notna(sbn["ch_d"]) else np.nan
        ust = pas.ambil("USGG10YR:IND")
        selisih = f"; selisih dengan US Treasury 10Y {angka(100 * (sbn['last'] - ust['last']), 0)} bps" if ust else ""
        one = {"badge": "Biaya pendanaan", "angka": angka(sbn["last"], 2), "satuan": "%",
               "delta": f"{'▲' if bps > 0 else '▼'} {angka(bps, 0, True)} bps hari ini", "warna_delta": "#F87171" if bps > 0 else "#34D399",
               "label": "Yield SBN tenor 10 tahun", "rentang": "Setahun lalu → terakhir", "spark": titik_pasar(sbn, t_akhir),
               "makna": (f"Yield {_naik_turun(sbn['ch_m'])} {angka(abs(100 * sbn['ch_m']), 0)} bps dalam sebulan{selisih}. "
                         "Yield lebih tinggi menjadi acuan kenaikan biaya penerbitan utang baru; "
                         "bukan kenaikan langsung beban bunga seluruh utang eksisting."),
               "sumber": "Sumber: Trading Economics"}
    b = pas.P[(pas.P["kelompok"] == "biaya_pendanaan") & pas.P["negara_id"].isin(k.NEG)] if not pas.P.empty else pd.DataFrame()
    if len(b):
        b = b[b["nama"].astype(str).str.strip().str.upper().str.endswith(" 10Y")].groupby("negara_id").tail(1)
    naik = int((b["ch_m"] > 0).sum()) if len(b) else 0
    turun = int((b["ch_m"] < 0).sum()) if len(b) else 0
    dn = {"judul": "Arah biaya pendanaan pemerintah, sebulan",
          "sub": f"Distribusi {len(b)} pasar obligasi pemerintah menurut perubahan yield 10Y",
          "items": [("Yield naik (mengetat)", naik, VERM), ("Tetap", len(b) - naik - turun, "#94A3B8"),
                    ("Yield turun (melonggar)", turun, TEAL)],
          "tengah": (f"{naik}/{len(b)}", "mengetat"), "sumber": "Sumber: Trading Economics; diolah"}
    kom = []
    for c in cfg["komoditas"]:
        r = pas.ambil(c["simbol"])
        if r and pd.notna(r["pct_d"]):
            kom.append({"label": f"{c['label']} ({c['peran']})", "nilai": r["pct_d"], "netral": True})
    kartu = []
    for simbol, tag, tipe, warna, nama in [(cfg["indonesia"]["ihsg"], "Harga aset", "area", TEAL, "IHSG"),
                                           ("XAL1:COM", "Komoditas", "bar", INK, "Batu bara")]:
        r = pas.ambil(simbol)
        if not r:
            continue
        tt = titik_pasar(r, t_akhir)
        svg = sparkline(tt, warna, w=220, h=44, area=False) if tipe == "area" else mini_batang([v for _, v in tt], warna)
        kartu.append(kartu_mini(tag, angka(r["last"], 2 if r["last"] < 1000 else 0), svg,
                                f"{nama} {_naik_turun(r['pct_m'])} {angka(abs(r['pct_m']), 1)}% sebulan dan "
                                f"{_naik_turun(r['pct_y'])} {angka(abs(r['pct_y']), 1)}% setahun."))
    return {"baris": baris, "acuan": 0.0, "mv_data": kom, "mv_satuan": "%", "posisi_rupiah": pos,
            "kicker": "Tab 3 • Kondisi Keuangan dan Risiko", "unit": "Nilai tukar terhadap USD, perubahan sebulan (%)",
            "judul": "Pembiayaan melonggar atau mengetat — dan dari mana tekanannya?", "sub": sub,
            "hero": batang_peringkat(baris, 0.0, "0%", "%", 2), "sumber_hero": "Sumber: Trading Economics; diolah",
            "legend": ("Terkuat", "Rupiah", "Lainnya"), "one": one, "donut": dn,
            "mv_judul": "Pergerakan Harga Komoditas Utama Indonesia",
            "mv_sub": "Perubahan harga harian (%) — makna berbeda bagi eksportir dan importir, tanpa warna baik/buruk",
            "movers": movers(kom, 2), "mini": "".join(kartu)}


# ============================================================ halaman
def _blok_tab(kode: str, t: dict, aktif: bool) -> str:
    one = t["one"]
    if one:
        spark = sparkline(one["spark"], VERM, gelap=True)
        one_html = (f"<div><div class='one-h'><span>The One Number</span><span>{e(one['badge'])}</span></div>"
                    f"<div class='one-n'><span class='big'>{one['angka']}<small>{one['satuan']}</small></span>"
                    f"<span class='dl' style='color:{one['warna_delta']}'>{one['delta']}</span></div>"
                    f"<p class='one-l'>{e(one['label'])}</p><div class='one-sp'><div class='one-sph'><span>Tren</span>"
                    f"<span>{e(one['rentang'])}</span></div>{spark}</div></div>"
                    f"<div><h3 class='one-t'>{e(one['makna'])}</h3><p class='one-s'>{e(one['sumber'])}</p></div>")
    else:
        one_html = "<div class='na'>Data tidak tersedia.</div>"
    dn = t["donut"]
    total = sum(v for _, v, _ in dn["items"])
    legend = "".join(f"<li><span><i style='background:{w}'></i>{e(lbl)}</span><b>{v}"
                     f"<em> ({angka(100 * v / total if total else 0, 0)}%)</em></b></li>" for lbl, v, w in dn["items"])
    l1, l2, l3 = t["legend"]
    return f"""
<div class="tab" data-tab="{kode}" style="display:{'block' if aktif else 'none'}">
 <section class="hero">
  <div class="hero-l">
   <div class="kick"><span class="kr">{e(t['kicker'])}</span><span class="ku">{e(t['unit'])}</span></div>
   <h2>{e(t['judul'])}</h2><p class="sub">{e(t['sub'])}</p>
   {t['hero']}
   <div class="hero-f"><span>{e(t['sumber_hero'])}</span><span class="lg"><i style="background:{VERM}"></i>{e(l1)}
   <i style="background:{TEAL}"></i>{e(l2)}<i style="background:{INK}"></i>{e(l3)}</span></div>
  </div>
  <aside class="one">{one_html}</aside>
 </section>
 <section class="row2">
  <div class="m-a"><span class="kt t-teal">Struktur &amp; Distribusi</span><h3>{e(dn['judul'])}</h3><p class="msub">{e(dn['sub'])}</p>
   <div class="dwrap">{donut(dn['items'], dn['tengah'][0], dn['tengah'][1])}<ul class="dleg">{legend}</ul></div>
   <p class="src">{e(dn['sumber'])}</p></div>
  <div class="m-b"><span class="kt t-verm">Peringkat Hari Ini</span><h3>{e(t['mv_judul'])}</h3><p class="msub">{e(t['mv_sub'])}</p>
   <div class="mvs">{t['movers']}</div><p class="src">Diurutkan berdasarkan besarnya perubahan</p></div>
  <div class="m-c"><div class="kt-row"><span class="kt">Catatan Kilat</span><span class="kx">Indonesia</span></div>
   <div class="mss">{t['mini'] or "<div class='na'>Data tidak tersedia.</div>"}</div></div>
 </section>
</div>"""


def bangun_dailybrief(D: dict, kelompok=None, cohort=True, penulis=None) -> str:
    """Tampilan baku: Signal Edition (bento gelap). Versi kertas lama: bangun_dailybrief_klasik."""
    from .signalbrief import bangun_signal
    return bangun_signal(D, kelompok, cohort, penulis)


def bangun_dailybrief_klasik(D: dict, kelompok=None, cohort=True) -> str:
    k = Konteks(D, kelompok, cohort, 0)
    cfg = kfg_infografis()
    pas = Pasar(D.get("pasar"))
    t_pasar = pas.waktu()
    t_akhir = (t_pasar + pd.Timedelta(hours=7)).tz_localize(None) if t_pasar is not None else pd.Timestamp.today()
    sekarang = datetime.now()
    edisi = "Edisi Pagi" if sekarang.hour < 11 else ("Edisi Siang" if sekarang.hour < 15 else "Edisi Sore")
    hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][sekarang.weekday()]

    tabs = [("siklus", "Siklus Ekonomi", tab_siklus(k, pas)), ("inflasi", "Inflasi & Kebijakan", tab_inflasi(k, pas)),
            ("keuangan", "Keuangan & Risiko", tab_keuangan(k, pas, cfg, t_akhir))]
    tombol = "".join(f"<button class='tb{' on' if i == 0 else ''}' data-t='{c}'>{e(n)}</button>" for i, (c, n, _) in enumerate(tabs))
    isi = "".join(_blok_tab(c, t, i == 0) for i, (c, _, t) in enumerate(tabs))

    # pita indikator kunci
    def pita(label, nilai, ubah, warna):
        return (f"<div class='tk'><span class='tk-l'>{e(label)}</span><div class='tk-r'><span class='tk-n'>{nilai}</span>"
                f"<span class='tk-u' style='color:{warna}'>{ubah}</span></div></div>")
    ri = cfg["indonesia"]
    items = []
    bi = k.obs[(k.obs["negara_id"] == "IDN") & (k.obs["indikator_id"] == "policy")].sort_values("periode")
    if len(bi):
        dd = bi["nilai"].diff()
        dd = dd[dd.fillna(0) != 0]
        last_d = dd.iloc[-1] if len(dd) else 0
        items.append(pita("BI-Rate", f"{angka(bi['nilai'].iloc[-1], 2)}%",
                          f"{'▲' if last_d > 0 else '▼' if last_d < 0 else '●'} {angka(100 * last_d, 0, True)} bps"
                          + (f" ({bln(bi.loc[dd.index[-1], 'periode'], '%b %Y')})" if len(dd) else ""), SLATE))
    for simbol, label, jenis in [(ri["rupiah"], "USD / IDR", "kurs"), (ri["sbn10"], "SBN 10Y", "yield"), (ri["ihsg"], "IHSG", "harga"),
                                 ("CO1:COM", "Minyak Brent", "harga"), ("SPX:IND", "S&P 500", "harga")]:
        r = pas.ambil(simbol)
        if not r:
            continue
        if jenis == "kurs":
            v = nilai_vs_usd(simbol, r["pct_d"])
            items.append(pita(label, angka(r["last"], 0), f"{'▼ Rp melemah' if v < 0 else '▲ Rp menguat'} {angka(abs(v), 2)}%",
                              VERM if v < 0 else TEAL))
        elif jenis == "yield":
            bps = 100 * r["ch_d"]
            items.append(pita(label, f"{angka(r['last'], 2)}%", f"{'▲' if bps > 0 else '▼'} {angka(bps, 0, True)} bps",
                              VERM if bps > 0 else TEAL))
        else:
            items.append(pita(label, angka(r["last"], 2 if r["last"] < 1000 else 0),
                              f"{'▲' if r['pct_d'] > 0 else '▼'} {angka(r['pct_d'], 2, True)}%", TEAL if r["pct_d"] > 0 else VERM))
    t_pasar_txt = bln(t_akhir, "%d %b %Y %H:%M") + " WIB" if t_pasar is not None else "n.a."
    demo = ("<div class='demo'>MODE DEMO — angka sintetis untuk uji tampilan. Jangan dikutip.</div>"
            if D.get("mode") == "demo" else "")

    css = f"""
*{{box-sizing:border-box}}
body{{margin:0;background:{PAPER};color:{INK};font-family:'Inter','Segoe UI',system-ui,Arial,sans-serif;-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1400px;margin:0 auto;padding:22px 32px}}
.serif{{font-family:'Newsreader',Georgia,'Times New Roman',serif}} .mono,.kt,.kick,.tb,.src,.tk,.mv-v,.dv,.big,.one-h,.ms-t,.ms-m{{font-family:'JetBrains Mono',Consolas,'Courier New',monospace}}
header{{border-top:2px solid {INK};border-bottom:1px solid {RULE};padding-bottom:16px;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap}}
.tab-v{{width:64px;height:6px;background:{VERM};margin-bottom:12px}}
h1{{font-family:'Newsreader',Georgia,serif;font-size:42px;font-weight:700;margin:0;letter-spacing:-.01em;line-height:1}}
h1 em{{color:{VERM};font-weight:500;font-size:26px;margin-left:10px}}
.meta{{margin-top:8px;font-size:12px;color:{SLATE};text-transform:uppercase;letter-spacing:.08em;font-family:'JetBrains Mono',Consolas,monospace}}
.meta b{{color:{INK}}} .meta i{{color:{RULE};font-style:normal;margin:0 8px}}
.tb{{padding:7px 16px;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.08em;border:1px solid {RULE};
 background:transparent;color:{SLATE};border-radius:2px;cursor:pointer;margin-left:6px}}
.tb.on{{background:{INK};color:{PAPER};border-color:{INK}}} .tb:hover{{border-color:{INK};color:{INK}}} .tb.on:hover{{color:{PAPER}}}
.hero{{display:grid;grid-template-columns:8fr 4fr;border-bottom:1px solid {RULE}}}
.hero-l{{padding:24px 32px 22px 0;border-right:1px solid {RULE}}}
.kick{{display:flex;justify-content:space-between;font-size:11px}} .kr{{color:{VERM};font-weight:700;text-transform:uppercase;letter-spacing:.14em}}
.ku{{color:{SLATE}}}
.hero h2{{font-family:'Newsreader',Georgia,serif;font-size:29px;margin:6px 0 6px;line-height:1.15}}
.sub{{font-size:14px;color:{SLATE};margin:0 0 16px;max-width:760px;line-height:1.5}}
.rk{{position:relative;padding-top:18px}}
.rk-b{{display:grid;grid-template-columns:140px 1fr;align-items:center;height:27px}}
.rk-b.rk-id .rk-l{{color:{TEAL}}}
.rk-l{{font-size:13px;font-weight:600;padding-right:10px;text-align:right;border-right:1.5px solid {INK};height:100%;display:flex;align-items:center;justify-content:flex-end}}
.rk-t{{position:relative;height:17px}} .rk-x{{position:absolute;top:0;bottom:0;border-radius:1px}}
.rk-v{{position:absolute;top:50%;transform:translateY(-50%);font:700 11.5px 'JetBrains Mono',Consolas,monospace;white-space:nowrap}}
.rk-acuan{{position:absolute;top:0;bottom:0;border-left:1.3px dashed {SLATE};z-index:1}}
.rk-acuan span{{position:absolute;top:0;left:6px;font:600 10px 'JetBrains Mono',Consolas,monospace;color:{SLATE};white-space:nowrap}}
.rk-nol{{position:absolute;top:18px;bottom:0;border-left:1px solid #b9b5a9}}
.hero-f{{margin-top:12px;padding-top:10px;border-top:1px solid {RULE};display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;
 font:11px 'JetBrains Mono',Consolas,monospace;color:{SLATE}}}
.lg i{{display:inline-block;width:10px;height:10px;margin:0 5px 0 12px;vertical-align:-1px;border-radius:1px}}
.one{{background:{INK};color:{PAPER};margin:24px 0 24px 24px;padding:26px 28px;border-radius:2px;display:flex;flex-direction:column;justify-content:space-between}}
.one-h{{display:flex;justify-content:space-between;border-bottom:1px solid rgba(255,255,255,.15);padding-bottom:12px;margin-bottom:20px;font-size:10px;
 text-transform:uppercase;letter-spacing:.2em}} .one-h span:first-child{{color:{VERM};font-weight:700}} .one-h span:last-child{{color:rgba(255,255,255,.7);letter-spacing:.08em}}
.one-n{{display:flex;align-items:baseline;gap:12px}} .big{{font-size:66px;font-weight:700;letter-spacing:-.04em;line-height:1}}
.big small{{font-size:26px;margin-left:2px;opacity:.75}} .dl{{font:600 14px 'JetBrains Mono',Consolas,monospace}}
.one-l{{font:11.5px 'JetBrains Mono',Consolas,monospace;text-transform:uppercase;letter-spacing:.06em;color:rgba(255,255,255,.6);margin:8px 0 0}}
.one-sp{{margin:22px 0 18px;background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.1);padding:10px 12px;border-radius:2px}}
.one-sph{{display:flex;justify-content:space-between;font:10px 'JetBrains Mono',Consolas,monospace;color:rgba(255,255,255,.5);margin-bottom:6px}}
.spark{{width:100%;height:56px;overflow:visible}} .mini{{width:100%;height:44px}}
.one-t{{font-family:'Newsreader',Georgia,serif;font-size:19px;line-height:1.35;margin:0;font-weight:600}}
.one-s{{font:10px 'JetBrains Mono',Consolas,monospace;color:rgba(255,255,255,.45);margin:16px 0 0;padding-top:12px;border-top:1px solid rgba(255,255,255,.15);
 text-transform:uppercase;letter-spacing:.06em}}
.row2{{display:grid;grid-template-columns:5fr 4fr 3fr;border-bottom:1px solid {RULE}}}
.row2>div{{padding:24px 28px;display:flex;flex-direction:column}} .m-a{{padding-left:0!important;border-right:1px solid {RULE}}}
.m-b{{border-right:1px solid {RULE}}} .m-c{{padding-right:0!important}}
.kt{{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.14em}} .t-teal{{color:{TEAL}}} .t-verm{{color:{VERM}}}
.row2 h3{{font-family:'Newsreader',Georgia,serif;font-size:21px;margin:4px 0 2px;line-height:1.25}}
.msub{{font-size:12px;color:{SLATE};margin:2px 0 0}}
.dwrap{{display:flex;align-items:center;gap:24px;margin:20px 0;flex:1}}
.donut{{position:relative;width:176px;height:176px;flex-shrink:0}} .donut svg{{width:100%;height:100%}}
.donut-c{{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}}
.dv{{font-size:24px;font-weight:700}} .dl{{}} .donut-c .dl{{font:10px 'JetBrains Mono',Consolas,monospace;text-transform:uppercase;color:{SLATE};margin-top:4px}}
.dleg{{list-style:none;margin:0;padding:0;width:100%;font-size:12.5px}}
.dleg li{{display:flex;justify-content:space-between;border-bottom:1px solid {RULE};padding:7px 0}} .dleg li:last-child{{border:0}}
.dleg i{{display:inline-block;width:10px;height:10px;margin-right:8px;border-radius:1px}} .dleg b{{font-family:'JetBrains Mono',Consolas,monospace}}
.dleg em{{font-style:normal;color:{SLATE};font-weight:400}}
.src{{font-size:10px;color:{SLATE};text-transform:uppercase;letter-spacing:.06em;padding-top:8px;border-top:1px solid {RULE};margin:auto 0 0}}
.mvs{{margin:16px 0}} .mv{{padding:9px 0;border-bottom:1px solid {RULE}}} .mv:last-child{{border:0}}
.mv-h{{display:flex;justify-content:space-between;font-size:12.5px;margin-bottom:5px;gap:8px}} .mv-n{{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}}
.mv-v{{font-weight:700;white-space:nowrap}} .mv-tr{{height:6px;background:rgba(226,224,216,.8)}} .mv-tr div{{height:100%}}
.kt-row{{display:flex;justify-content:space-between}} .kx{{font:10px 'JetBrains Mono',Consolas,monospace;color:{SLATE}}}
.mss{{display:flex;flex-direction:column;gap:14px;margin-top:14px;flex:1;justify-content:center}}
.ms{{background:rgba(255,255,255,.7);border:1px solid {RULE};padding:13px 14px;border-radius:2px}}
.ms-h{{display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}} .ms-t{{font-size:10px;font-weight:700;text-transform:uppercase;color:{SLATE};letter-spacing:.08em}}
.ms-m{{font-size:12px;font-weight:700;background:{PAPER};border:1px solid {RULE};padding:2px 6px}}
.ms p{{font-size:12.5px;font-weight:500;margin:6px 0 0;line-height:1.4}}
.ticker{{display:grid;grid-template-columns:repeat({max(len(items), 1)},1fr);border-bottom:1px solid {INK};background:rgba(255,255,255,.5)}}
.tk{{padding:15px 16px;border-right:1px solid {RULE}}} .tk:last-child{{border:0}}
.tk-l{{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:{SLATE}}}
.tk-r{{display:flex;justify-content:space-between;align-items:baseline;margin-top:6px;gap:6px;flex-wrap:wrap}}
.tk-n{{font-size:20px;font-weight:700}} .tk-u{{font-size:11.5px;font-weight:600}}
footer{{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:12px 0 4px;font:11px 'JetBrains Mono',Consolas,monospace;color:{SLATE}}}
.na{{color:{SLATE};font-size:12px;padding:12px 0}}
.demo{{background:#fdecea;color:#8a1c1c;font-weight:700;padding:8px 12px;margin:8px 0;font-size:13px}}
@media (max-width:1000px){{.hero,.row2{{grid-template-columns:1fr}} .hero-l{{border-right:0;padding-right:0}} .one{{margin:0 0 20px}}
 .row2>div{{padding-left:0!important;padding-right:0!important;border-right:0!important;border-top:1px solid {RULE}}} .ticker{{grid-template-columns:1fr 1fr}}}}
@media print{{.tb{{display:none}} .tab{{display:block!important;page-break-after:always}} body{{background:#fff}}}}
"""
    js = """
document.querySelectorAll('.tb').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.tb').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 document.querySelectorAll('.tab').forEach(t=>t.style.display=(t.dataset.tab===b.dataset.t)?'block':'none');}));
"""
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DAILYBRIEF — {edisi} | {hari}, {bln(sekarang, '%d %b %Y')}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&family=Newsreader:opsz,wght@6..72,500;6..72,600;6..72,700&display=swap" rel="stylesheet">
<style>{css}</style></head><body><div class="wrap">
<header><div><div class="tab-v"></div><h1>DAILYBRIEF<em class="serif"><i>{edisi}</i></em></h1>
<div class="meta"><b>{hari}, {bln(sekarang, '%d %b %Y')}</b><i>|</i>Pokja Pertumbuhan · DJSEF<i>|</i>Data pasar per {e(t_pasar_txt)}</div></div>
<nav>{tombol}</nav></header>{demo}
{isi}
<section class="ticker" aria-label="Indikator harian kunci">{''.join(items)}</section>
<footer><span>DAILYBRIEF — {edisi} · {len(k.NEG)} negara/agregat dipantau · dibangkitkan {bln(sekarang, '%d %b %Y %H:%M')} WIB</span>
<span>Data aktual Trading Economics (sumber resmi asal di dashboard rinci); kalimat dibentuk otomatis dari data, tanpa proyeksi.</span></footer>
</div><script>{js}</script></body></html>"""
