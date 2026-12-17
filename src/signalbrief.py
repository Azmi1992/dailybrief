"""DAILYBRIEF — tampilan "Signal Brief" (bento gelap), adaptasi templat SIGNAL BRIEF Visual Edition.

Susunan tiap tab (tiga tab konsep tetap: Siklus Ekonomi · Inflasi & Kebijakan · Keuangan & Risiko):
  0. Pita berjalan (ticker) harga pasar terakhir.
  1. Cerita utama: judul berbasis angka + grafik area riwayat Indonesia dengan garis acuan (median ekonomi
     pembanding / US Treasury) + angka utama.
  2. Kolom kanan: donat distribusi + "3 Hal yang Perlu Dibaca" (kalimat dibentuk otomatis dari angka).
  3. Baris kedua: peringkat antarekonomi · radar posisi relatif Indonesia (persentil) · alur transmisi.
  4. "Pulse Hari Ini": kartu Indonesia dengan garis tren + daftar pergerakan terbesar.

Prinsip: hanya data nyata (Trading Economics), tanpa proyeksi atau target rekaan; median ≠ angka dunia;
inflasi dan komoditas tidak diberi warna baik/buruk; satu sumbu-y per grafik; tanpa CDN JavaScript
(SVG + JS kecil), sehingga tetap terbuka tanpa internet (fon jatuh ke fon sistem).
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime

import numpy as np
import pandas as pd

from .dailybrief import seri, tab_inflasi, tab_keuangan, tab_siklus, titik_pasar
from .infografis import Pasar, angka, bln, e, kfg_infografis, nilai_vs_usd, per
from .laporan_html import Konteks

# ------------------------------------------------------------------ palet (gelap)
BG, KARTU, GARIS, TEKS, REDUP, REDUP2 = "#090C12", "#111827", "#1E293B", "#F1F5F9", "#94A3B8", "#64748B"
CYAN, AMBER, CORAL, EMERALD, VIOLET = "#38BDF8", "#F59E0B", "#FF5C5C", "#10B981", "#A78BFA"
NETRAL = "#CBD5E1"


# ============================================================ util
def _ts(x) -> pd.Timestamp:
    t = pd.Timestamp(x)
    return t.tz_localize(None) if t.tzinfo else t


def _tanda(v) -> str:
    return "▲" if v > 0 else ("▼" if v < 0 else "●")


def _naik_turun(v, naik="naik", turun="turun", tetap="tetap"):
    if v is None or pd.isna(v):
        return tetap
    return naik if v > 0 else (turun if v < 0 else tetap)


def _skala_bagus(lo, hi, n=5):
    """Tick 'rapi' untuk sumbu-y."""
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    kasar = (hi - lo) / max(n - 1, 1)
    p = 10 ** math.floor(math.log10(kasar))
    for m in (1, 2, 2.5, 5, 10):
        if kasar <= m * p:
            langkah = m * p
            break
    a = math.floor(lo / langkah) * langkah
    b = math.ceil(hi / langkah) * langkah
    return [a + i * langkah for i in range(int(round((b - a) / langkah)) + 1)]


def _median_kohort(k: Konteks, iid: str, frek: str) -> pd.Series:
    """Median per periode antarnegara dan kawasan yang dipantau; hanya periode yang dilaporkan ≥ separuh ekonomi."""
    o = k.obs[(k.obs["indikator_id"] == iid) & k.obs["negara_id"].isin(k.NEG)].copy()
    if o.empty:
        return pd.Series(dtype=float)
    o["p"] = pd.to_datetime(o["periode"]).dt.to_period(frek).dt.to_timestamp()
    g = o.groupby("p")["nilai"].agg(["median", "count"])
    batas = max(3, math.ceil(0.5 * len(k.NEG)))
    return g.loc[g["count"] >= batas, "median"]


def _seri_idn(k: Konteks, iid: str, n: int) -> list[tuple[pd.Timestamp, float]]:
    s = seri(k, "IDN", iid, n)
    return [(_ts(t), float(v)) for t, v in zip(s["periode"], s["nilai"]) if pd.notna(v)]


def _riwayat_pasar(D: dict, simbol: str, pas: Pasar, t_akhir, hari: int = 730) -> list[tuple[pd.Timestamp, float]]:
    ph = D.get("pasar_hist")
    if isinstance(ph, pd.DataFrame) and len(ph):
        h = ph[ph["simbol"].astype(str).str.upper() == simbol.upper()].copy()
        if len(h) >= 10:
            h["tanggal"] = pd.to_datetime(h["tanggal"], errors="coerce")
            h = h.dropna().sort_values("tanggal")
            h = h[h["tanggal"] >= h["tanggal"].max() - pd.Timedelta(days=hari)]
            titik = [(_ts(t), float(v)) for t, v in zip(h["tanggal"], h["close"])]
            r = pas.ambil(simbol)
            if r and pd.notna(r.get("last")) and _ts(t_akhir) > titik[-1][0]:
                titik.append((_ts(t_akhir), float(r["last"])))  # harga terakhir hari ini
            return titik
    return titik_pasar(pas.ambil(simbol), t_akhir)


# ============================================================ SVG: grafik garis/area
def grafik_garis(seri_list: list[dict], frek: str, satuan: str = "%", d: int = 1, w: int = 860, h: int = 320,
                 id_: str = "g") -> str:
    """seri_list: {nama, titik[(ts, v)], warna, gaya: area|garis|putus|tangga}. Satu sumbu-y."""
    seri_list = [s for s in seri_list if s.get("titik") and len(s["titik"]) >= 2]
    if not seri_list:
        return "<div class='na'>Riwayat tidak tersedia.</div>"
    semua = [v for s in seri_list for _, v in s["titik"]]
    t0 = min(s["titik"][0][0] for s in seri_list)
    t1 = max(s["titik"][-1][0] for s in seri_list)
    rentang = (t1 - t0).total_seconds() or 1
    tick = _skala_bagus(min(semua), max(semua))
    lo, hi = tick[0], tick[-1]
    kiri, kanan, atas, bawah = 46, 14, 12, 26
    pw, ph_ = w - kiri - kanan, h - atas - bawah

    def X(t):
        return kiri + pw * (t - t0).total_seconds() / rentang

    def Y(v):
        return atas + ph_ * (1 - (v - lo) / ((hi - lo) or 1))

    out = [f"<svg viewBox='0 0 {w} {h}' class='gl' id='{id_}' preserveAspectRatio='none' role='img'>",
           f"<defs><linearGradient id='{id_}-a' x1='0' y1='0' x2='0' y2='1'>"
           f"<stop offset='0%' stop-color='{seri_list[0]['warna']}' stop-opacity='.32'/>"
           f"<stop offset='100%' stop-color='{seri_list[0]['warna']}' stop-opacity='0'/></linearGradient></defs>"]
    for v in tick:
        out.append(f"<line x1='{kiri}' x2='{w - kanan}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='{GARIS}' stroke-width='1'/>"
                   f"<text x='{kiri - 8}' y='{Y(v) + 3.5:.1f}' text-anchor='end' class='ax'>{angka(v, 1 if (hi - lo) < 10 else 0)}</text>")
    if lo < 0 < hi:
        out.append(f"<line x1='{kiri}' x2='{w - kanan}' y1='{Y(0):.1f}' y2='{Y(0):.1f}' stroke='{REDUP2}' stroke-width='1'/>")
    # label sumbu-x: tahun, atau bulan bila rentang < 18 bulan
    if (t1 - t0).days > 540:
        ticks_x = [pd.Timestamp(y, 1, 1) for y in range(t0.year + 1, t1.year + 1)]
        langkah = max(1, math.ceil(len(ticks_x) / 8))
        ticks_x = ticks_x[::langkah]
        fmt = "%Y"
    else:
        ticks_x = list(pd.date_range(t0.normalize() + pd.offsets.MonthBegin(1), t1, freq="2MS"))
        fmt = "%b %y"
    for t in ticks_x:
        out.append(f"<line x1='{X(t):.1f}' x2='{X(t):.1f}' y1='{atas}' y2='{h - bawah}' stroke='{GARIS}' stroke-width='1' stroke-dasharray='2 4'/>"
                   f"<text x='{X(t):.1f}' y='{h - 8}' text-anchor='middle' class='ax'>{bln(t, fmt)}</text>")
    for i, s in enumerate(seri_list):
        tt = s["titik"]
        if s.get("gaya") == "tangga":
            pts = []
            for j, (t, v) in enumerate(tt):
                if j:
                    pts.append(f"{X(t):.1f},{Y(tt[j - 1][1]):.1f}")
                pts.append(f"{X(t):.1f},{Y(v):.1f}")
        else:
            pts = [f"{X(t):.1f},{Y(v):.1f}" for t, v in tt]
        if s.get("gaya") == "area":
            out.append(f"<polygon points='{X(tt[0][0]):.1f},{h - bawah} {' '.join(pts)} {X(tt[-1][0]):.1f},{h - bawah}' fill='url(#{id_}-a)'/>")
        dash = " stroke-dasharray='6 5'" if s.get("gaya") == "putus" else ""
        lebar = 2.4 if s.get("gaya") == "area" else 1.8
        out.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{s['warna']}' stroke-width='{lebar}'"
                   f" stroke-linejoin='round' stroke-linecap='round'{dash} vector-effect='non-scaling-stroke'/>")
        for tx, tv in (tt if len(tt) <= 12 else tt[-1:]):
            out.append(f"<circle cx='{X(tx):.1f}' cy='{Y(tv):.1f}' r='4' fill='{s['warna']}' stroke='{BG}' stroke-width='2'/>")
    # lapisan hover: kolom per titik seri utama; nilai seri lain = observasi terakhir ≤ tanggal itu
    utama = seri_list[0]["titik"]
    xs = [X(t) for t, _ in utama]
    for j, (t, v) in enumerate(utama):
        a = kiri if j == 0 else (xs[j - 1] + xs[j]) / 2
        b = (w - kanan) if j == len(utama) - 1 else (xs[j] + xs[j + 1]) / 2
        bagian = []
        for s in seri_list:
            cocok = [vv for tt_, vv in s["titik"] if tt_ <= t]
            if cocok:
                bagian.append(f"{s['nama']}: {angka(cocok[-1], d)}{satuan}")
        tip = f"{per(t, frek) if frek in ('Q', 'M') else bln(t, '%d %b %Y')} — " + " · ".join(bagian)
        out.append(f"<rect x='{a:.1f}' y='{atas}' width='{max(b - a, 1):.1f}' height='{ph_}' fill='transparent' "
                   f"data-x='{xs[j]:.1f}' data-tip='{e(tip)}' class='hv'/>")
    out.append(f"<line class='xh' x1='0' x2='0' y1='{atas}' y2='{h - bawah}' stroke='{REDUP}' stroke-width='1' visibility='hidden'/>")
    out.append("</svg>")
    return "".join(out)


def legenda(seri_list: list[dict]) -> str:
    out = []
    for s in seri_list:
        if not s.get("titik") or len(s["titik"]) < 2:
            continue
        gaya = (f"border-top:2px dashed {s['warna']};height:0" if s.get("gaya") == "putus"
                else f"background:{s['warna']};height:2px")
        out.append(f"<span class='lgi'><i style='{gaya}'></i>{e(s['nama'])}</span>")
    return "".join(out)


# ============================================================ SVG: donat, sparkline, radar
def donat(items: list[tuple[str, float, str]]) -> str:
    tot = sum(v for _, v, _ in items) or 1
    r, c = 70, 2 * math.pi * 70
    out, mulai = ["<svg viewBox='0 0 180 180' class='dn'>"], 0.0
    out.append(f"<circle cx='90' cy='90' r='{r}' fill='none' stroke='{GARIS}' stroke-width='18'/>")
    for lbl, v, w in items:
        if v <= 0:
            continue
        p = v / tot
        celah = 2.5 if p < 1 else 0
        out.append(f"<circle cx='90' cy='90' r='{r}' fill='none' stroke='{w}' stroke-width='18' "
                   f"stroke-dasharray='{max(p * c - celah, 0.1):.2f} {c:.2f}' stroke-dashoffset='{-mulai * c:.2f}' "
                   f"transform='rotate(-90 90 90)'><title>{e(lbl)}: {int(v)} ({angka(100 * p, 0)}%)</title></circle>")
        mulai += p
    out.append("</svg>")
    return "".join(out)


def spark(titik, warna=CYAN, w=220, h=48) -> str:
    if not titik or len(titik) < 2:
        return "<div class='na'>Tren tidak tersedia</div>"
    if isinstance(titik[0], tuple):
        t0, t1 = titik[0][0], titik[-1][0]
        rr = (t1 - t0).total_seconds() or 1
        xs = [(t - t0).total_seconds() / rr for t, _ in titik]
        ys = [v for _, v in titik]
    else:
        xs = [i / (len(titik) - 1) for i in range(len(titik))]
        ys = list(titik)
    lo, hi = min(ys), max(ys)
    r = (hi - lo) or 1
    pts = [(4 + x * (w - 8), 4 + (1 - (y - lo) / r) * (h - 8)) for x, y in zip(xs, ys)]
    garis = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    gid = f"s{abs(hash((garis, warna))) % 10**8}"
    return (f"<svg viewBox='0 0 {w} {h}' class='sp' preserveAspectRatio='none'><defs><linearGradient id='{gid}' x1='0' y1='0' x2='0' y2='1'>"
            f"<stop offset='0%' stop-color='{warna}' stop-opacity='.28'/><stop offset='100%' stop-color='{warna}' stop-opacity='0'/>"
            f"</linearGradient></defs><polygon points='{pts[0][0]:.1f},{h} {garis} {pts[-1][0]:.1f},{h}' fill='url(#{gid})'/>"
            f"<polyline points='{garis}' fill='none' stroke='{warna}' stroke-width='1.8' vector-effect='non-scaling-stroke'/>"
            f"<circle cx='{pts[-1][0]:.1f}' cy='{pts[-1][1]:.1f}' r='3' fill='{warna}'/></svg>")


def radar(dim: list[dict]) -> str:
    """dim: {label, p (0–100 persentil Indonesia), ket}. Acuan median = 50."""
    dim = [x for x in dim if x and x.get("p") is not None and pd.notna(x["p"])]
    if len(dim) < 3:
        return "<div class='na'>Data belum cukup untuk radar (perlu ≥ 3 dimensi).</div>"
    n, cx, cy, R = len(dim), 190, 140, 92

    def P(i, v):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + R * v / 100 * math.cos(a), cy + R * v / 100 * math.sin(a)

    out = ["<svg viewBox='0 0 380 285' class='rd'>"]
    for lv in (25, 50, 75, 100):
        pts = " ".join(f"{P(i, lv)[0]:.1f},{P(i, lv)[1]:.1f}" for i in range(n))
        out.append(f"<polygon points='{pts}' fill='none' stroke='{GARIS}' stroke-width='1'/>")
    for i in range(n):
        x, y = P(i, 100)
        out.append(f"<line x1='{cx}' y1='{cy}' x2='{x:.1f}' y2='{y:.1f}' stroke='{GARIS}'/>")
        lx, ly = P(i, 122)
        anc = "middle" if abs(lx - cx) < 12 else ("start" if lx > cx else "end")
        out.append(f"<text x='{lx:.1f}' y='{ly + 3:.1f}' text-anchor='{anc}' class='rl'>{e(dim[i]['label'])}</text>")
    med = " ".join(f"{P(i, 50)[0]:.1f},{P(i, 50)[1]:.1f}" for i in range(n))
    out.append(f"<polygon points='{med}' fill='none' stroke='{AMBER}' stroke-width='1.6' stroke-dasharray='5 4'/>")
    idn = " ".join(f"{P(i, d_['p'])[0]:.1f},{P(i, d_['p'])[1]:.1f}" for i, d_ in enumerate(dim))
    out.append(f"<polygon points='{idn}' fill='{CYAN}' fill-opacity='.18' stroke='{CYAN}' stroke-width='2'/>")
    for i, d_ in enumerate(dim):
        x, y = P(i, d_["p"])
        out.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4.5' fill='{CYAN}' stroke='{BG}' stroke-width='1.5'>"
                   f"<title>{e(d_['label'])}: persentil {angka(d_['p'], 0)} — {e(d_['ket'])}</title></circle>")
    out.append("</svg>")
    return "".join(out)


# ============================================================ komponen HTML
def batang(baris: list[dict], acuan, label_acuan: str, satuan="%", d=1, netral=False, w_pemimpin=CORAL) -> str:
    baris = [b for b in baris if b["nilai"] is not None and pd.notna(b["nilai"])][:12]
    if not baris:
        return "<div class='na'>Data tidak tersedia.</div>"
    vals = [b["nilai"] for b in baris] + ([acuan] if acuan is not None and pd.notna(acuan) else [])
    lo, hi = min(0, min(vals)), max(0, max(vals))
    r = (hi - lo) or 1
    nol = 100 * (0 - lo) / r
    out = ["<div class='rk'>"]
    if acuan is not None and pd.notna(acuan):
        out.append(f"<div class='rk-ac' style='left:calc(120px + (100% - 120px - 56px) * {(acuan - lo) / r:.4f})'>"
                   f"<span>{e(label_acuan)}</span></div>")
    for b in baris:
        w_ = CYAN if b["peran"] == "indonesia" else (w_pemimpin if b["peran"] == "pemimpin" and not netral else
                                                       (AMBER if b["peran"] == "pemimpin" else "#475569"))
        kiri = nol if b["nilai"] >= 0 else 100 * (b["nilai"] - lo) / r
        lebar = abs(b["nilai"]) / r * 100
        out.append(f"<div class='rk-b{' rk-id' if b['peran'] == 'indonesia' else ''}' title='{e(b['label'])}: "
                   f"{angka(b['nilai'], d)}{satuan} ({e(b.get('ket', ''))})'><span class='rk-l'>{e(b['label'])}</span>"
                   f"<span class='rk-t'><i style='left:{kiri:.2f}%;width:{max(lebar, .6):.2f}%;background:{w_}'></i></span>"
                   f"<span class='rk-v'>{angka(b['nilai'], d, b['nilai'] < 0)}{satuan}</span></div>")
    out.append("</div>")
    return "".join(out)


def daftar_movers(mv: list[dict], satuan: str, d=2) -> str:
    mv = [m for m in mv if m.get("nilai") is not None and pd.notna(m["nilai"])]
    if not mv:
        return "<div class='na'>Data tidak tersedia.</div>"
    mv = sorted(mv, key=lambda m: abs(m["nilai"]), reverse=True)[:6]
    mx = max(abs(m["nilai"]) for m in mv) or 1
    out = []
    for m in mv:
        w_ = NETRAL if m.get("netral") else (EMERALD if m["nilai"] > 0 else CORAL)
        out.append(f"<div class='mv'><div class='mv-h'><span>{e(m['label'])}</span><b style='color:{w_}'>{_tanda(m['nilai'])} "
                   f"{angka(m['nilai'], d, True)}{satuan}</b></div><div class='mv-t'><i style='width:{100 * abs(m['nilai']) / mx:.0f}%;"
                   f"background:{w_}'></i></div></div>")
    return "".join(out)


def kartu_pulse(tag: str, nilai: str, ubah: str, warna_ubah: str, titik, ket: str, warna=CYAN) -> str:
    return (f"<div class='bento pl'><div class='pl-h'><span class='tag'>{e(tag)}</span><span class='pl-k'>{e(ket)}</span></div>"
            f"<div class='pl-n'><b>{nilai}</b><span style='color:{warna_ubah}'>{ubah}</span></div>{spark(titik, warna)}</div>")


_NODE_TERAKHIR: list[dict] = []


def alur(node: list[dict], landasan: str, catatan: str) -> str:
    node = [n for n in node if n]
    _NODE_TERAKHIR[:] = node
    if len(node) < 2:
        return "<div class='na'>Data tidak tersedia.</div>"
    out = ["<div class='fl'>"]
    for i, n in enumerate(node):
        out.append(f"<button class='fn{' on' if i == 0 else ''}' data-d='{e(n['detail'])}'><span class='fn-i'>{i + 1:02d}</span>"
                   f"<span class='fn-l'>{e(n['label'])}</span><span class='fn-v'>{n['nilai']}</span>"
                   f"<span class='fn-u' style='color:{n.get('warna', REDUP)}'>{n['ubah']}</span></button>")
        if i < len(node) - 1:
            out.append("<svg class='fa' viewBox='0 0 40 12'><line x1='0' y1='6' x2='32' y2='6' class='flow-line' "
                       f"stroke='{CYAN}' stroke-width='2'/><polygon points='32,1 40,6 32,11' fill='{CYAN}'/></svg>")
    out.append(f"</div><div class='fd'>{e(node[0]['detail'])}</div>"
               f"<p class='fx'><b>Landasan:</b> {e(landasan)}</p><p class='fx'>{e(catatan)}</p>")
    return "".join(out)


# ============================================================ data turunan per tab
def _node_indikator(k: Konteks, iid: str, label: str, d=1) -> dict | None:
    s = seri(k, "IDN", iid, 2)
    if s.empty:
        return None
    v = float(s["nilai"].iloc[-1])
    f_ = s["frekuensi"].iloc[-1]
    sat = "" if k.INFO.loc[iid, "satuan"] == "poin" else "%"
    dlt = float(v - s["nilai"].iloc[-2]) if len(s) == 2 else np.nan
    ubah = f"{_tanda(dlt)} {angka(dlt, d, True)} {'poin' if sat == '' else 'pp'}" if pd.notna(dlt) else "–"
    return {"label": label, "nilai": f"{angka(v, d)}{sat}", "ubah": ubah,
            "raw": v, "delta": dlt if pd.notna(dlt) else None,
            "periode": per(s["periode"].iloc[-1], f_), "satuan": sat or "poin",
            "detail": (f"{k.INFO.loc[iid, 'nama']} Indonesia {angka(v, d)}{sat} pada {per(s['periode'].iloc[-1], f_)}"
                       + (f", {_naik_turun(dlt)} {angka(abs(dlt), d)} {'poin' if sat == '' else 'pp'} dari periode sebelumnya."
                          if pd.notna(dlt) else "."))}


def _node_pasar(pas: Pasar, simbol: str, label: str, jenis: str) -> dict | None:
    r = pas.ambil(simbol)
    if not r:
        return None
    if jenis == "yield":
        bps = 100 * r["ch_m"] if pd.notna(r.get("ch_m")) else np.nan
        return {"label": label, "nilai": f"{angka(r['last'], 2)}%", "ubah": f"{_tanda(bps)} {angka(bps, 0, True)} bps/bln",
                "raw": r["last"], "delta": bps if pd.notna(bps) else None,
                "detail": f"{label} {angka(r['last'], 2)}%, {_naik_turun(bps)} {angka(abs(bps), 0)} bps dalam sebulan."}
    if jenis == "kurs":
        v = nilai_vs_usd(simbol, r["pct_m"])
        return {"label": label, "nilai": angka(r["last"], 0), "ubah": f"{'Rp menguat' if v > 0 else 'Rp melemah'} {angka(abs(v), 2)}%/bln",
                "raw": r["last"], "delta": v if pd.notna(v) else None,
                "warna": EMERALD if v > 0 else CORAL,
                "detail": f"USD/IDR {angka(r['last'], 0)}; rupiah {'menguat' if v > 0 else 'melemah'} {angka(abs(v), 2)}% terhadap USD dalam sebulan."}
    return {"label": label, "nilai": angka(r["last"], 2), "ubah": f"{_tanda(r['pct_m'])} {angka(r['pct_m'], 2, True)}%/bln",
            "raw": r["last"], "delta": r["pct_m"] if pd.notna(r["pct_m"]) else None,
            "detail": f"{label} {angka(r['last'], 2)}, {_naik_turun(r['pct_m'])} {angka(abs(r['pct_m']), 2)}% dalam sebulan."}


def _persentil(nilai_idn, semua) -> float | None:
    semua = [v for v in semua if v is not None and pd.notna(v)]
    if nilai_idn is None or pd.isna(nilai_idn) or len(semua) < 4:
        return None
    lebih_rendah = sum(v < nilai_idn for v in semua)
    sama = sum(v == nilai_idn for v in semua)
    return 100 * (lebih_rendah + 0.5 * (sama - 1)) / (len(semua) - 1)


def _dim_ringkas(k: Konteks, iid: str, label: str) -> dict | None:
    g = k.RINGKAS[(k.RINGKAS["indikator_id"] == iid) & k.RINGKAS["negara_id"].isin(k.NEG)]
    idn = g[g["negara_id"] == "IDN"]
    if idn.empty:
        return None
    v = float(idn["nilai_terakhir"].iloc[0])
    p = _persentil(v, list(g["nilai_terakhir"]))
    sat = "" if k.INFO.loc[iid, "satuan"] == "poin" else "%"
    return {"label": label, "p": p, "ket": f"Indonesia {angka(v, 1)}{sat}; {len(g)} ekonomi"} if p is not None else None


# ============================================================ halaman
def _blok(kode: str, t: dict, aktif: bool) -> str:
    dn = dict(t["donut"])
    peta = {"#0F766E": EMERALD, "#DC2626": CORAL, "#94A3B8": "#64748B"}
    dn["items"] = [(l, v, peta.get(w, w)) for l, v, w in dn["items"]]
    if t.get("donut_netral"):
        dn["items"] = [(l, v, w) for (l, v, _), w in zip(dn["items"], [CYAN, "#64748B", AMBER])]
    total = sum(v for _, v, _ in dn["items"])
    dom = max(dn["items"], key=lambda x: x[1])
    dn["tengah"] = (f"{int(dom[1])}/{int(total)}", dom[0].split(" (")[0].lower())
    leg = "".join(f"<li><i style='background:{w}'></i><span>{e(l)}</span><b>{int(v)}<em> {angka(100 * v / total if total else 0, 0)}%</em></b></li>"
                  for l, v, w in dn["items"])
    hal = "".join(f"<li><span class='no'>{i + 1}</span><p>{e(x)}</p></li>" for i, x in enumerate(t["tiga"]) if x)
    pulse = "".join(t["pulse"]) or "<div class='na'>Data tidak tersedia.</div>"
    return f"""
<div class="tab fade-in" data-tab="{kode}" style="display:{'block' if aktif else 'none'}">
 <section class="g12">
  <article class="bento hero c8">
   <div class="acc"></div>
   <div class="hero-top">
    <div class="hero-txt">
     <div class="badges"><span class="badge">{e(t['kicker'])}</span><span class="per">{e(t['hero_periode'])}</span></div>
     <h2>{t['headline']}</h2>
     <p class="deck">{e(t.get('deck') or t['sub'])}</p>{"<p class='ai'>" + e(t['label_ai']) + "</p>" if t.get('label_ai') else ""}
    </div>
    <div class="metric"><p class="m-l">{e(t['m_label'])}</p><p class="m-v" style="color:{t['m_warna']}">{t['m_nilai']}</p>
     <p class="m-d">{t['m_delta']}</p></div>
   </div>
   <div class="chart-wrap">{t['grafik']}<div class="tip"></div></div>
   <div class="hero-f"><span>{e(t['sumber_grafik'])}</span><span class="lg">{t['legenda']}</span></div>
  </article>
  <aside class="bento c4 side">
   <div><div class="kh"><span class="kick amber">Struktur &amp; Distribusi</span></div>
    <h3>{e(dn['judul'])}</h3><p class="msub">{e(dn['sub'])}</p>
    <div class="dn-w">{donat(dn['items'])}<div class="dn-c"><b>{e(dn['tengah'][0])}</b><span>{e(dn['tengah'][1])}</span></div></div>
    <ul class="dleg">{leg}</ul></div>
   <div class="hal"><h4 class="kick cyan">Asesmen Utama</h4><ul>{hal}</ul></div>
  </aside>
 </section>
 <section class="g12">
  <div class="bento c5"><div class="kh"><span class="kick coral">Peringkat Antarekonomi</span><span class="unit">{e(t['unit'])}</span></div>
   <h3>{e(t['rk_judul'])}</h3><p class="msub">{e(t['rk_sub'])}</p>{t['batang']}
   <p class="src">{e(t['sumber_hero'])}</p></div>
  <div class="bento c3"><div class="kh"><span class="kick emerald">Posisi Relatif Indonesia</span></div>
   <h3>{e(t['rd_judul'])}</h3><p class="msub">Persentil Indonesia di antara negara dan kawasan yang dipantau (0 = terendah, 100 = tertinggi).
   Luar = nilai lebih tinggi, bukan penilaian baik/buruk.</p>
   {t['radar']}<div class="lg mini"><span class="lgi"><i style="background:{CYAN};height:2px"></i>Indonesia</span>
   <span class="lgi"><i style="border-top:2px dashed {AMBER};height:0"></i>Median (persentil 50)</span></div></div>
  <div class="bento c4"><div class="kh"><span class="kick violet">Alur Transmisi</span><span class="unit">klik node</span></div>
   <h3>{e(t['fl_judul'])}</h3>{t['alur']}</div>
 </section>
 <section>
  <div class="sec-h"><h3>Indikator Domestik Terkini</h3><span>Indonesia — rilis terakhir, perubahan, dan tren</span></div>
  <div class="g4">{pulse}</div>
 </section>
 <section class="bento"><div class="kh"><span class="kick coral">Pergerakan Terbesar</span><span class="unit">{e(t['mv_sub'])}</span></div>
  <h3>{e(t['mv_judul'])}</h3><div class="mvg">{daftar_movers(t['mv_data'], t['mv_satuan'])}</div></section>
</div>"""


def _sorot(teks: str) -> str:
    """Sorot angka pertama di judul (gaya hero)."""
    teks = e(teks)
    return re.sub(r"(\d[\d.,]*\s?(?:%|bps|pp)?(?:\s?yoy)?)", r"<span class='hl'>\1</span>", teks, count=1)


def bangun_signal(D: dict, kelompok=None, cohort=True, penulis=None) -> str:
    k = Konteks(D, kelompok, cohort, 0)
    cfg = kfg_infografis()
    pas = Pasar(D.get("pasar"))
    t_pasar = pas.waktu()
    t_akhir = (t_pasar + pd.Timedelta(hours=7)).tz_localize(None) if t_pasar is not None else pd.Timestamp.today()
    sekarang = datetime.utcnow() + pd.Timedelta(hours=7)
    hari = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"][sekarang.weekday()]
    ri = cfg["indonesia"]
    n_neg = len(k.NEG)

    # ---------------- Tab 1: Siklus
    t1 = tab_siklus(k, pas)
    s_idn = _seri_idn(k, "gdp_yoy", 24)
    med = _median_kohort(k, "gdp_yoy", "Q")
    s_med = [(_ts(p), float(v)) for p, v in med.items() if s_idn and _ts(p) >= s_idn[0][0]]
    sl = [{"nama": "Indonesia", "titik": s_idn, "warna": CYAN, "gaya": "area"},
          {"nama": f"Median lintas negara", "titik": s_med, "warna": AMBER, "gaya": "putus"}]
    if s_idn:
        v, v0 = s_idn[-1][1], (s_idn[-2][1] if len(s_idn) > 1 else np.nan)
        m_last = med.iloc[-1] if len(med) else np.nan
        posisi = ("di atas" if v > m_last else "di bawah") if pd.notna(m_last) else None
        t1.update(headline=(f"Ekonomi Indonesia tumbuh <span class='hl'>{angka(v, 2)}% yoy</span>"
                            + (f", {posisi} median {n_neg} negara dan kawasan yang dipantau ({angka(m_last, 1)}%)" if posisi else "")),
                  hero_periode=f"{per(s_idn[0][0], 'Q')} – {per(s_idn[-1][0], 'Q')}",
                  m_label="PDB riil Indonesia, yoy", m_nilai=f"{angka(v, 2)}%", m_warna=CYAN,
                  m_delta=(f"<span style='color:{EMERALD if v - v0 > 0 else CORAL}'>{_tanda(v - v0)} {angka(v - v0, 2, True)} pp</span> vs triwulan lalu"
                           if pd.notna(v0) else ""))
        # Gunakan median pada periode PDB Indonesia yang sama, bukan rilis
        # terbaru negara lain. Cakupan median tetap tercantum pada grafik.
        p_idn = s_idn[-1][0].to_period("Q").start_time
        m_sama = med.get(p_idn, np.nan)
        pembanding = (f", {'di atas' if v > m_sama else 'di bawah' if v < m_sama else 'sama dengan'} median "
                      f"negara dan kawasan yang dipantau {angka(m_sama, 1)}% pada periode yang sama" if pd.notna(m_sama) else "")
        t1["bukti_utama"] = {"nilai": v, "delta": v - v0 if pd.notna(v0) else None,
                             "teks": f"PDB Indonesia tumbuh {angka(v, 2)}% yoy pada {per(s_idn[-1][0], 'Q')}{pembanding}."}
    else:
        t1.update(headline="PDB Indonesia belum tersedia", hero_periode="", m_label="PDB riil Indonesia, yoy",
                  m_nilai="n.a.", m_warna=REDUP, m_delta="")
    t1.update(grafik=grafik_garis(sl, "Q", "%", 1, id_="g1"), legenda=legenda(sl),
              sumber_grafik="Sumber: BPS & badan statistik nasional via Trading Economics; median berbobot sama, bukan angka dunia")
    t1.update(rk_judul="Pertumbuhan PDB riil, rilis terakhir", rk_sub=t1["sub"],
              batang=batang(t1["baris"], t1["acuan"], f"Median {angka(t1['acuan'], 1)}%" if t1["acuan"] is not None else ""),
              rd_judul="Siklus: posisi Indonesia",
              radar=radar([_dim_ringkas(k, "gdp_yoy", "PDB yoy"), _dim_ringkas(k, "ip_yoy", "Produksi ind."),
                           _dim_ringkas(k, "rs_yoy", "Penjualan ritel"), _dim_ringkas(k, "biz_conf", "Keyakinan bisnis"),
                           _dim_ringkas(k, "cons_conf", "Keyakinan konsumen"), _dim_ringkas(k, "exp_yoy", "Ekspor yoy")]),
              fl_judul="Survei → produksi → permintaan → tenaga kerja",
              alur=alur([_node_indikator(k, "biz_conf", "Keyakinan bisnis"), _node_indikator(k, "ip_yoy", "Produksi industri"),
                         _node_indikator(k, "rs_yoy", "Penjualan ritel"), _node_indikator(k, "unemp", "Pengangguran")],
                        "ko-gerak indikator siklus bisnis — survei cenderung mendahului produksi, tenaga kerja tertinggal "
                        "(Burns & Mitchell 1946; Stock & Watson 1999).",
                        "Urutan menggambarkan jalur yang lazim; panah tidak mengukur kausalitas pada data ini."))
    it = {l: int(v) for l, v, _ in t1["donut"]["items"]}
    t1["alur_node"] = list(_NODE_TERAKHIR)
    t1["tiga"] = [t1["one"]["makna"] if t1.get("one") else None,
                  (f"Ringkasan momentum lintas kelompok data: {it.get('Menguat', 0)} negara menguat, {it.get('Campuran', 0)} campuran, "
                   f"{it.get('Melemah', 0)} melemah — bobot sama, bukan probabilitas resesi."), t1["sub"]]
    t1["pulse"] = [kartu_pulse(tag, nd["nilai"], nd["ubah"], REDUP, _seri_idn(k, iid, 12), ket)
                   for iid, tag, ket in [("rs_yoy", "Konsumsi", "Penjualan ritel, yoy"), ("cons_conf", "Keyakinan", "Konsumen, indeks"),
                                         ("biz_conf", "Dunia usaha", "Keyakinan bisnis"), ("ip_yoy", "Produksi", "Produksi industri, yoy"),
                                         ("unemp", "Tenaga kerja", "Tingkat pengangguran"), ("exp_yoy", "Ekspor", "Nilai ekspor, yoy"),
                                         ("gdp_qoq", "PDB", "PDB riil, qoq")]
                   if (nd := _node_indikator(k, iid, tag))][:4]

    # ---------------- Tab 2: Inflasi
    t2 = tab_inflasi(k, pas)
    c_idn = _seri_idn(k, "cpi_yoy", 48)
    cmed = _median_kohort(k, "cpi_yoy", "M")
    c_med = [(_ts(p), float(v)) for p, v in cmed.items() if c_idn and _ts(p) >= c_idn[0][0]]
    bi = seri(k, "IDN", "policy", 400)
    bi_t = [(_ts(p), float(v)) for p, v in zip(bi["periode"], bi["nilai"]) if c_idn and _ts(p) >= c_idn[0][0] - pd.Timedelta(days=120)]
    if c_idn and bi_t and bi_t[-1][0] < c_idn[-1][0]:
        bi_t.append((c_idn[-1][0], bi_t[-1][1]))
    sl2 = [{"nama": "Inflasi IHK Indonesia", "titik": c_idn, "warna": CYAN, "gaya": "area"},
           {"nama": "Median inflasi lintas negara", "titik": c_med, "warna": AMBER, "gaya": "putus"},
           {"nama": "BI-Rate", "titik": bi_t, "warna": VIOLET, "gaya": "tangga"}]
    if c_idn:
        v, v0 = c_idn[-1][1], (c_idn[-2][1] if len(c_idn) > 1 else np.nan)
        bi_txt = f"; BI-Rate {angka(bi['nilai'].iloc[-1], 2)}%" if len(bi) else ""
        t2.update(headline=f"Inflasi Indonesia <span class='hl'>{angka(v, 2)}% yoy</span>, {_naik_turun(v - v0)} dari {angka(v0, 2)}%{bi_txt}",
                  hero_periode=f"{per(c_idn[0][0], 'M')} – {per(c_idn[-1][0], 'M')}",
                  m_label="Inflasi IHK Indonesia, yoy", m_nilai=f"{angka(v, 2)}%", m_warna=CYAN,
                  m_delta=f"<span style='color:{NETRAL}'>{_tanda(v - v0)} {angka(v - v0, 2, True)} pp</span> vs bulan lalu")
    else:
        t2.update(headline="Inflasi Indonesia belum tersedia", hero_periode="", m_label="Inflasi IHK Indonesia",
                  m_nilai="n.a.", m_warna=REDUP, m_delta="")
    t2.update(grafik=grafik_garis(sl2, "M", "%", 2, id_="g2"), legenda=legenda(sl2),
              sumber_grafik="Sumber: BPS, Bank Indonesia, dan badan statistik nasional via Trading Economics. Tanpa sasaran inflasi (belum diverifikasi)")
    t2.update(rk_judul="Inflasi umum, rilis terakhir", rk_sub=t2["sub"],
              batang=batang(t2["baris"], t2["acuan"], f"Median {angka(t2['acuan'], 1)}%" if t2["acuan"] is not None else "", netral=True),
              rd_judul="Harga & kebijakan: posisi Indonesia",
              radar=radar([_dim_ringkas(k, "cpi_yoy", "IHK yoy"), _dim_ringkas(k, "core_yoy", "Inti yoy"),
                           _dim_ringkas(k, "ppi_yoy", "Produsen yoy"), _dim_ringkas(k, "cpi_mtm", "IHK mtm"),
                           _dim_ringkas(k, "policy", "Suku bunga")]),
              fl_judul="Harga produsen → inti → umum → suku bunga",
              alur=alur([_node_indikator(k, "ppi_yoy", "Harga produsen", 2), _node_indikator(k, "core_yoy", "Inflasi inti", 2),
                         _node_indikator(k, "cpi_yoy", "Inflasi umum", 2), _node_indikator(k, "policy", "BI-Rate", 2)],
                        "penerusan biaya produsen ke harga konsumen (Clark 1995) dan respons suku bunga kebijakan "
                        "terhadap inflasi (aturan Taylor, Taylor 1993).",
                        "Urutan menggambarkan jalur yang lazim; panah tidak mengukur kausalitas pada data ini."))
    t2["alur_node"] = list(_NODE_TERAKHIR)
    t2["donut_netral"] = True
    t2["tiga"] = [(f"Inflasi IHK Indonesia {angka(c_idn[-1][1], 2)}% yoy; " + t2["one"]["makna"][0].lower() + t2["one"]["makna"][1:])
                  if t2.get("one") and c_idn else None,
                  f"{t2['donut']['sub']}: {', '.join(f'{v} {l.lower()}' for l, v in t2['kebijakan'].items())}.", t2["sub"]]
    t2["pulse"] = [kartu_pulse(tag, nd["nilai"], nd["ubah"], REDUP, _seri_idn(k, iid, 24), ket, VIOLET if iid == "policy" else CYAN)
                   for iid, tag, ket in [("core_yoy", "Inflasi inti", "% yoy"), ("ppi_yoy", "Harga produsen", "% yoy"),
                                         ("cpi_mtm", "Inflasi bulanan", "% mtm"), ("policy", "BI-Rate", "% suku bunga kebijakan")]
                   if (nd := _node_indikator(k, iid, tag, 2))]

    # ---------------- Tab 3: Keuangan
    t3 = tab_keuangan(k, pas, cfg, t_akhir)
    sbn_h = _riwayat_pasar(D, ri["sbn10"], pas, t_akhir)
    ust_h = _riwayat_pasar(D, "USGG10YR:IND", pas, t_akhir)
    sl3 = [{"nama": "SBN 10Y", "titik": sbn_h, "warna": CYAN, "gaya": "area"},
           {"nama": "US Treasury 10Y", "titik": ust_h, "warna": AMBER, "gaya": "putus"}]
    sbn, ust = pas.ambil(ri["sbn10"]), pas.ambil("USGG10YR:IND")
    if sbn:
        bps_d = 100 * sbn["ch_d"] if pd.notna(sbn.get("ch_d")) else np.nan
        bps_m = 100 * sbn["ch_m"] if pd.notna(sbn.get("ch_m")) else np.nan
        spread = f"; selisih dengan US Treasury {angka(100 * (sbn['last'] - ust['last']), 0)} bps" if ust else ""
        t3.update(headline=(f"Yield SBN 10 tahun <span class='hl'>{angka(sbn['last'], 2)}%</span>, "
                            f"{_naik_turun(bps_m)} {angka(abs(bps_m), 0)} bps sebulan{spread}"),
                  hero_periode=(f"{bln(sbn_h[0][0], '%d %b %Y')} – {bln(sbn_h[-1][0], '%d %b %Y')}" if sbn_h else ""),
                  m_label="Yield SBN 10Y", m_nilai=f"{angka(sbn['last'], 2)}%", m_warna=CYAN,
                  m_delta=(f"<span style='color:{CORAL if bps_d > 0 else EMERALD}'>{_tanda(bps_d)} {angka(bps_d, 0, True)} bps</span> hari ini"
                           if pd.notna(bps_d) else ""))
    else:
        t3.update(headline="Yield SBN belum tersedia", hero_periode="", m_label="Yield SBN 10Y", m_nilai="n.a.",
                  m_warna=REDUP, m_delta="")
    t3.update(grafik=grafik_garis(sl3, "D", "%", 2, id_="g3"), legenda=legenda(sl3),
              sumber_grafik=("Sumber: Trading Economics; harga penutupan harian. Yield naik = biaya pendanaan lebih mahal"
                             if len(sbn_h) > 12 else "Sumber: Trading Economics. Riwayat harian belum tersedia — titik: setahun lalu, "
                             "awal tahun, sebulan, seminggu, kemarin, terakhir. Yield naik = biaya pendanaan lebih mahal"))
    # radar tab 3
    b10 = pas.P[(pas.P["kelompok"] == "biaya_pendanaan") & pas.P["negara_id"].isin(k.NEG)] if not pas.P.empty and "kelompok" in pas.P else pd.DataFrame()
    if len(b10):
        b10 = b10[b10["nama"].astype(str).str.strip().str.upper().str.endswith(" 10Y")].groupby("negara_id").tail(1)
    dim3 = [_dim_ringkas(k, "debt_gdp", "Utang/PDB"), _dim_ringkas(k, "ca_gdp", "Trans. berjalan")]
    if len(b10) and (b10["negara_id"] == "IDN").any():
        vi = float(b10.loc[b10["negara_id"] == "IDN", "last"].iloc[0])
        dim3.append({"label": "Yield 10Y", "p": _persentil(vi, list(b10["last"])), "ket": f"Indonesia {angka(vi, 2)}%; {len(b10)} pasar"})
        vm = float(b10.loc[b10["negara_id"] == "IDN", "ch_m"].iloc[0])
        dim3.append({"label": "Δ yield 1 bln", "p": _persentil(vm, list(b10["ch_m"])), "ket": f"Indonesia {angka(100 * vm, 0, True)} bps"})
    kurs = [(b["label"], b["nilai"]) for b in t3["baris"]]
    if any(l == "IDR" for l, _ in kurs):
        vi = next(v for l, v in kurs if l == "IDR")
        dim3.append({"label": "Kurs 1 bln", "p": _persentil(vi, [v for _, v in kurs]), "ket": f"rupiah {angka(vi, 2, True)}%"})
    t3.update(rk_judul="Mata uang kawasan terhadap USD, sebulan",
              rk_sub=t3["sub"], batang=batang(t3["baris"], 0.0, "0%", "%", 2, w_pemimpin=EMERALD),
              rd_judul="Keuangan: posisi Indonesia", radar=radar(dim3),
              fl_judul="UST 10Y → dolar AS → rupiah → SBN 10Y",
              alur=alur([_node_pasar(pas, "USGG10YR:IND", "US Treasury 10Y", "yield"), _node_pasar(pas, "DXY:CUR", "Indeks dolar (DXY)", "harga"),
                         _node_pasar(pas, ri["rupiah"], "Rupiah (USD/IDR)", "kurs"), _node_pasar(pas, ri["sbn10"], "SBN 10Y", "yield")],
                        "siklus keuangan global — imbal hasil dan dolar AS memengaruhi arus modal, kurs, dan yield "
                        "negara berkembang (Rey 2013; paritas suku bunga).",
                        "Urutan menggambarkan jalur yang lazim; panah tidak mengukur kausalitas pada data ini."))
    t3["alur_node"] = list(_NODE_TERAKHIR)
    kom_top = sorted([m for m in t3["mv_data"] if pd.notna(m["nilai"])], key=lambda m: abs(m["nilai"]), reverse=True)
    t3["tiga"] = [t3["one"]["makna"] if t3.get("one") else None, t3["sub"],
                  (f"Pergerakan komoditas terbesar hari ini: {kom_top[0]['label']} {angka(kom_top[0]['nilai'], 2, True)}%."
                   if kom_top else t3["donut"]["sub"] + ".")]
    t3["pulse"] = []
    for simbol, tag, ket, d_, jenis in [(ri["ihsg"], "IHSG", "Indeks saham BEI", 0, "harga"), (ri["rupiah"], "Rupiah", "USD/IDR", 0, "kurs"),
                                        ("DXY:CUR", "Dolar AS", "Indeks DXY", 2, "harga"), ("XAL1:COM", "Batu bara", "USD/ton", 2, "kom")]:
        r = pas.ambil(simbol)
        if not r:
            continue
        if jenis == "kurs":
            v = nilai_vs_usd(simbol, r["pct_d"])
            ubah, w_ = f"{'▲ Rp menguat' if v > 0 else '▼ Rp melemah'} {angka(abs(v), 2)}%", (EMERALD if v > 0 else CORAL)
        else:
            ubah = f"{_tanda(r['pct_d'])} {angka(r['pct_d'], 2, True)}% hari ini"
            w_ = NETRAL if jenis == "kom" else (EMERALD if r["pct_d"] > 0 else CORAL)
        t3["pulse"].append(kartu_pulse(tag, angka(r["last"], d_), ubah, w_, _riwayat_pasar(D, simbol, pas, t_akhir, 365), ket,
                                       AMBER if jenis == "kom" else CYAN))

    tabs = [("siklus", "Siklus Ekonomi", t1), ("inflasi", "Inflasi & Kebijakan", t2), ("keuangan", "Keuangan & Risiko", t3)]
    from .narasi_editorial import susun
    for kode, _, t in tabs:
        # Simpan fakta asal sebelum menyusun asesmen. Cadangan mengikuti gaya
        # yang sama dan tetap berubah bila arah data berbalik.
        t["fakta_asal"] = list(t.get("tiga") or [])
        dasar = susun(kode, t)
        t["headline"], t["deck"], t["tiga"] = _sorot(dasar["headline"]), dasar["deck"], dasar["tiga"]
    # ---------------- narasi AI (opsional; angka diverifikasi, cadangan = kalimat otomatis)
    if penulis is not None:
        from .narasi_ai import fakta_tab
        for kode, _, t in tabs:
            try:
                nar, ket = penulis.tulis(kode, fakta_tab(t))
            except Exception as ex:  # noqa: BLE001
                nar, ket = None, f"gagal: {type(ex).__name__}"
            penulis.log.append({"tab": kode, "hasil": "ai" if nar else "otomatis", "keterangan": ket})
            if nar:
                t["headline"], t["deck"], t["tiga"] = _sorot(nar["headline"]), nar["deck"], nar["tiga"]
                t["label_ai"] = ("Narasi disusun AI (" + ket.split("(")[-1].rstrip(")") + "); angka dicocokkan dengan data masukan.")
    tombol = "".join(f"<button class='tb{' on' if i == 0 else ''}' data-t='{c}'>{e(n)}</button>" for i, (c, n, _) in enumerate(tabs))
    isi = "".join(_blok(c, t, i == 0) for i, (c, _, t) in enumerate(tabs))

    # ---------------- ticker
    tk = []
    for simbol, label, jenis in [(ri["rupiah"], "USD/IDR", "kurs"), (ri["sbn10"], "SBN 10Y", "yield"), (ri["ihsg"], "IHSG", "harga"),
                                 ("USGG10YR:IND", "UST 10Y", "yield"), ("DXY:CUR", "DXY", "harga"), ("SPX:IND", "S&P 500", "harga"),
                                 ("VIX:IND", "VIX", "harga"), ("CO1:COM", "Brent", "kom"), ("XAUUSD:CUR", "Emas", "kom"),
                                 ("XAL1:COM", "Batu bara", "kom"), ("PLO:COM", "CPO", "kom"), ("LN1:COM", "Nikel", "kom")]:
        r = pas.ambil(simbol)
        if not r or pd.isna(r.get("last")):
            continue
        if jenis == "kurs":
            v = nilai_vs_usd(simbol, r["pct_d"])
            u, w_ = f"{'▲' if v > 0 else '▼'} Rp {angka(abs(v), 2)}%", (EMERALD if v > 0 else CORAL)
        elif jenis == "yield":
            b_ = 100 * r["ch_d"]
            u, w_ = f"{_tanda(b_)} {angka(b_, 0, True)} bps", (CORAL if b_ > 0 else EMERALD)
        else:
            u = f"{_tanda(r['pct_d'])} {angka(r['pct_d'], 2, True)}%"
            w_ = NETRAL if jenis == "kom" else (EMERALD if r["pct_d"] > 0 else CORAL)
        nilai = f"{angka(r['last'], 2)}%" if jenis == "yield" else angka(r["last"], 2 if r["last"] < 1000 else 0)
        tk.append(f"<span class='ti'><b>{e(label)}</b> {nilai} <span style='color:{w_}'>{u}</span></span>")
    ticker = "".join(tk) * 2 if tk else "<span class='ti'>Harga pasar tidak tersedia</span>"

    t_pasar_txt = bln(t_akhir, "%d %b %Y %H:%M") + " WIB" if t_pasar is not None else "n.a."
    demo = ("<div class='demo'>MODE DEMO — angka sintetis untuk uji tampilan. Jangan dikutip.</div>" if D.get("mode") == "demo" else "")
    return HALAMAN.format(judul=f"DAILYBRIEF — {hari}, {bln(sekarang, '%d %b %Y')}", ticker=ticker, hari=e(hari),
                          tgl=e(bln(sekarang, "%d %b %Y")), tombol=tombol, isi=isi, demo=demo, t_pasar=e(t_pasar_txt),
                          n=n_neg, css=CSS, js=JS)


CSS = f"""
*{{box-sizing:border-box}}
body{{margin:0;background:{BG};color:{TEKS};font-family:'Inter',system-ui,'Segoe UI',Arial,sans-serif;-webkit-font-smoothing:antialiased;
 background-image:radial-gradient(ellipse 65% 40% at 15% 0%,rgba(56,189,248,.08),transparent 60%),
 radial-gradient(ellipse 55% 35% at 88% 8%,rgba(255,92,92,.06),transparent 58%),
 radial-gradient(ellipse 50% 40% at 50% 100%,rgba(16,185,129,.05),transparent 60%);background-attachment:fixed}}
.mono,.kick,.badge,.per,.m-l,.m-d,.hero-f,.ax,.unit,.src,.ti,.tag,.pl-k,.fn-i,.fn-u,.rk-v,.dleg b,.sec-h span,.tb,.meta{{font-family:'JetBrains Mono',Consolas,'Courier New',monospace}}
.disp,h1,h3,.m-v,.pl-n b,.dn-c b,.fn-v{{font-family:'Space Grotesk','Inter',system-ui,sans-serif}}
h2{{font-family:'Playfair Display',Georgia,'Times New Roman',serif}}
.tick-bar{{background:#06080D;border-bottom:1px solid {GARIS};display:flex;align-items:center;overflow:hidden}}
.live{{flex-shrink:0;background:{CORAL};color:{BG};font:700 10px 'JetBrains Mono',monospace;letter-spacing:.18em;padding:8px 14px;display:flex;gap:6px;align-items:center;z-index:2}}
.live i{{width:6px;height:6px;border-radius:50%;background:{BG};animation:ping 1.4s infinite}}
@keyframes ping{{50%{{opacity:.2}}}}
.tick-w{{overflow:hidden;flex:1;padding:6px 0}} .tick-t{{display:flex;width:max-content;animation:marquee 60s linear infinite}}
.tick-w:hover .tick-t{{animation-play-state:paused}} @keyframes marquee{{to{{transform:translateX(-50%)}}}}
.ti{{font-size:11.5px;color:{REDUP};padding:0 22px;border-right:1px solid {GARIS};white-space:nowrap;font-variant-numeric:tabular-nums}} .ti b{{color:{TEKS};font-weight:600}}
header{{position:sticky;top:0;z-index:30;background:rgba(9,12,18,.86);backdrop-filter:blur(14px);border-bottom:1px solid {GARIS}}}
.hd{{max-width:1440px;margin:0 auto;padding:13px 28px;display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap}}
.brand{{display:flex;align-items:center;gap:12px}} .logo{{width:36px;height:36px;border-radius:9px;padding:1.5px;background:linear-gradient(135deg,{CORAL},{AMBER},{CYAN})}}
.logo div{{width:100%;height:100%;border-radius:8px;background:{BG};display:flex;align-items:center;justify-content:center}}
h1{{font-size:20px;margin:0;letter-spacing:-.01em;line-height:1}} h1 span{{font:600 10px 'JetBrains Mono',monospace;letter-spacing:.2em;color:{AMBER};
 border:1px solid rgba(245,158,11,.3);background:rgba(245,158,11,.1);padding:2px 8px;border-radius:99px;margin-left:10px;vertical-align:3px}}
.meta{{font-size:11px;color:{REDUP};margin-top:4px}} .meta .dot{{color:{EMERALD}}} .meta i{{color:#334155;font-style:normal;margin:0 6px}}
.tb{{padding:7px 16px;border-radius:99px;font-size:12px;font-weight:600;border:1px solid {GARIS};background:rgba(17,24,39,.6);color:{REDUP};cursor:pointer;margin-left:6px}}
.tb:hover{{color:#fff;border-color:#475569}} .tb.on{{background:linear-gradient(135deg,rgba(56,189,248,.18),rgba(16,185,129,.14));border-color:rgba(56,189,248,.65);
 color:#F8FAFC;box-shadow:0 0 18px -4px rgba(56,189,248,.45)}}
main{{max-width:1440px;margin:0 auto;padding:22px 28px}} section{{margin-bottom:20px}}
.g12{{display:grid;grid-template-columns:repeat(12,1fr);gap:20px}} .c8{{grid-column:span 8}} .c4{{grid-column:span 4}} .c5{{grid-column:span 5}} .c3{{grid-column:span 3}}
.g4{{display:grid;grid-template-columns:repeat(4,1fr);gap:20px}}
.bento{{background:linear-gradient(160deg,rgba(20,27,42,.92),rgba(14,19,30,.96));border:1px solid {GARIS};border-radius:16px;padding:22px 24px;
 box-shadow:0 10px 30px -12px rgba(0,0,0,.65),inset 0 1px 0 rgba(255,255,255,.04);transition:border-color .25s;position:relative;overflow:hidden}}
.bento:hover{{border-color:rgba(56,189,248,.35)}}
.acc{{position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,{CYAN},{EMERALD},transparent)}}
.hero-top{{display:flex;justify-content:space-between;gap:18px;margin-bottom:14px}} .hero-txt{{max-width:720px}}
.badges{{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px}}
.badge{{font-size:10px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;padding:3px 9px;border-radius:4px;background:rgba(56,189,248,.14);color:{CYAN};border:1px solid rgba(56,189,248,.3)}}
.per{{font-size:11px;color:{REDUP}}}
h2{{font-size:30px;line-height:1.2;margin:0;font-weight:700;letter-spacing:-.01em}} .hl{{color:{CYAN};font-style:italic}}
.ai{{font:10.5px 'JetBrains Mono',monospace;color:{REDUP2};margin:8px 0 0}} .ai::before{{content:'✦ ';color:{VIOLET}}}
.deck{{font-size:13.5px;color:{REDUP};line-height:1.55;margin:10px 0 0}}
.metric{{flex-shrink:0;background:rgba(9,12,18,.6);border:1px solid {GARIS};border-radius:12px;padding:12px 16px;min-width:170px;text-align:right;align-self:flex-start}}
.m-l{{font-size:10px;text-transform:uppercase;letter-spacing:.08em;color:{REDUP};margin:0}} .m-v{{font-size:44px;font-weight:700;margin:4px 0 0;line-height:1;font-variant-numeric:tabular-nums}}
.m-d{{font-size:11px;color:{NETRAL};margin:6px 0 0}}
.chart-wrap{{position:relative}} .gl{{width:100%;height:320px;display:block}} .ax{{font-size:10.5px;fill:{REDUP2}}}
.tip{{position:absolute;pointer-events:none;display:none;background:rgba(9,12,18,.95);border:1px solid #334155;border-radius:8px;padding:7px 10px;
 font:11px 'JetBrains Mono',monospace;color:{TEKS};white-space:nowrap;z-index:5;transform:translate(-50%,-110%)}}
.hero-f{{margin-top:12px;padding-top:10px;border-top:1px solid {GARIS};display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font-size:10.5px;color:{REDUP2}}}
.lg{{display:flex;gap:14px;flex-wrap:wrap}} .lgi{{display:inline-flex;align-items:center;gap:6px;color:{REDUP};font:10.5px 'JetBrains Mono',monospace}} .lgi i{{display:inline-block;width:16px}}
.lg.mini{{justify-content:center;margin-top:4px}}
.side{{display:flex;flex-direction:column;justify-content:space-between;gap:18px}}
.kh{{display:flex;justify-content:space-between;align-items:center;gap:8px}}
.kick{{font-size:10px;font-weight:700;letter-spacing:.16em;text-transform:uppercase}} .amber{{color:{AMBER}}} .cyan{{color:{CYAN}}} .coral{{color:{CORAL}}}
.emerald{{color:{EMERALD}}} .violet{{color:{VIOLET}}} .unit{{font-size:10px;color:{REDUP2};text-align:right}}
h3{{font-size:17px;font-weight:700;margin:5px 0 3px;line-height:1.3}} .msub{{font-size:12px;color:{REDUP};margin:0 0 10px;line-height:1.45}}
.dn-w{{position:relative;width:176px;height:176px;margin:12px auto}} .dn{{width:100%;height:100%}}
.dn-c{{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none}}
.dn-c b{{font-size:24px}} .dn-c span{{font:10px 'JetBrains Mono',monospace;text-transform:uppercase;letter-spacing:.08em;color:{REDUP};margin-top:3px}}
.dleg{{list-style:none;margin:0;padding:0 0 12px;border-bottom:1px solid {GARIS};font-size:12px}}
.dleg li{{display:flex;align-items:center;gap:8px;padding:4px 0}} .dleg i{{width:9px;height:9px;border-radius:2px;flex-shrink:0}} .dleg span{{flex:1;color:{NETRAL}}}
.dleg em{{font-style:normal;color:{REDUP2};font-weight:400;margin-left:4px}}
.hal ul{{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-direction:column;gap:10px}}
.hal li{{display:flex;gap:10px;align-items:flex-start}} .hal .no{{flex-shrink:0;width:20px;height:20px;border-radius:6px;background:rgba(56,189,248,.14);color:{CYAN};
 font:700 11px 'JetBrains Mono',monospace;display:flex;align-items:center;justify-content:center}}
.hal p{{margin:0;font-size:12.5px;line-height:1.5;color:{NETRAL}}}
.rk{{position:relative;margin:6px 0 10px;padding-top:16px}}
.rk-b{{display:grid;grid-template-columns:120px 1fr 56px;align-items:center;height:22px;gap:0}}
.rk-l{{font-size:12px;color:{NETRAL};text-align:right;padding-right:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.rk-id .rk-l,.rk-id .rk-v{{color:{CYAN};font-weight:700}}
.rk-t{{position:relative;height:12px;background:rgba(30,41,59,.45);border-radius:3px}} .rk-t i{{position:absolute;top:0;bottom:0;border-radius:3px}}
.rk-v{{font-size:11px;color:{REDUP};text-align:right;font-variant-numeric:tabular-nums}}
.rk-ac{{position:absolute;top:0;bottom:0;border-left:1.5px dashed {AMBER};z-index:2;pointer-events:none}}
.rk-ac span{{position:absolute;top:0;left:5px;font:600 10px 'JetBrains Mono',monospace;color:{AMBER};white-space:nowrap}}
.src{{font-size:10px;color:{REDUP2};margin:8px 0 0;padding-top:8px;border-top:1px solid {GARIS};line-height:1.45}}
.rd{{width:100%;max-height:290px;display:block}} .rl{{font:10.5px 'Inter',sans-serif;fill:{NETRAL}}}
.fl{{display:flex;flex-direction:column;align-items:stretch;gap:4px;margin:12px 0}}
.fn{{display:grid;grid-template-columns:30px 1fr auto;grid-template-rows:auto auto;column-gap:10px;text-align:left;background:rgba(9,12,18,.55);
 border:1px solid {GARIS};border-radius:10px;padding:8px 12px;color:{TEKS};cursor:pointer;font:inherit}}
.fn:hover,.fn.on{{border-color:rgba(56,189,248,.6);box-shadow:0 0 14px -6px rgba(56,189,248,.6)}}
.fn-i{{grid-row:span 2;align-self:center;font-size:11px;color:{CYAN};font-weight:700}} .fn-l{{font-size:12.5px;font-weight:600}}
.fn-v{{font-size:16px;font-weight:700;text-align:right;font-variant-numeric:tabular-nums}} .fn-u{{grid-column:2/4;font-size:10.5px}}
.fa{{width:40px;height:12px;align-self:center;transform:rotate(90deg);margin:-2px 0}}
.flow-line{{stroke-dasharray:6 8;animation:dashFlow 1.6s linear infinite}} @keyframes dashFlow{{to{{stroke-dashoffset:-28}}}}
.fd{{font-size:12.5px;color:{TEKS};background:rgba(56,189,248,.07);border:1px solid rgba(56,189,248,.25);border-radius:8px;padding:9px 11px;line-height:1.45}}
.fx{{font-size:11px;color:{REDUP2};margin:8px 0 0;line-height:1.45}} .fx b{{color:{REDUP}}}
.sec-h{{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin:0 0 12px}} .sec-h h3{{font-size:19px;margin:0}}
.sec-h span{{font-size:11px;color:{REDUP2}}}
.pl{{padding:16px 18px}} .pl-h{{display:flex;justify-content:space-between;gap:8px;align-items:center}}
.tag{{font-size:10px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:{CYAN}}} .pl-k{{font-size:10px;color:{REDUP2};text-align:right}}
.pl-n{{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin:8px 0 6px;flex-wrap:wrap}}
.pl-n b{{font-size:26px;font-variant-numeric:tabular-nums}} .pl-n span{{font:11px 'JetBrains Mono',monospace}}
.sp{{width:100%;height:48px;display:block}}
.mvg{{display:grid;grid-template-columns:repeat(3,1fr);gap:6px 28px;margin-top:10px}}
.mv{{padding:6px 0;border-bottom:1px solid rgba(30,41,59,.7)}} .mv-h{{display:flex;justify-content:space-between;gap:8px;font-size:12.5px;color:{NETRAL};margin-bottom:5px}}
.mv-h b{{font:700 12px 'JetBrains Mono',monospace;white-space:nowrap}} .mv-t{{height:5px;background:rgba(30,41,59,.6);border-radius:3px}} .mv-t i{{display:block;height:100%;border-radius:3px}}
.na{{color:{REDUP2};font-size:12px;padding:10px 0}}
.demo{{background:rgba(255,92,92,.14);color:#FCA5A5;font-weight:700;padding:8px 12px;margin-bottom:14px;border-radius:8px;font-size:13px}}
footer{{max-width:1440px;margin:0 auto;padding:6px 28px 28px;display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;
 font:11px 'JetBrains Mono',monospace;color:{REDUP2}}} footer a{{color:{CYAN}}}
.fade-in{{animation:fade .35s ease-out}} @keyframes fade{{from{{opacity:.25;transform:translateY(4px)}}to{{opacity:1;transform:none}}}}
::-webkit-scrollbar{{width:6px;height:6px}} ::-webkit-scrollbar-track{{background:{BG}}} ::-webkit-scrollbar-thumb{{background:{GARIS};border-radius:3px}}
@media (max-width:1100px){{.c8,.c4,.c5,.c3{{grid-column:span 12}} .g4{{grid-template-columns:1fr 1fr}} .mvg{{grid-template-columns:1fr 1fr}}}}
@media (max-width:640px){{.hero-top{{flex-direction:column}} .metric{{text-align:left}} h2{{font-size:23px}} .g4,.mvg{{grid-template-columns:1fr}} main,.hd{{padding-left:14px;padding-right:14px}}}}
@media (prefers-reduced-motion:reduce){{.tick-t,.flow-line,.live i,.fade-in{{animation:none}}}}
@media print{{.tick-bar,.tb{{display:none}} .tab{{display:block!important;page-break-after:always}} header{{position:static}}}}
"""

JS = """
document.querySelectorAll('.tb').forEach(b=>b.addEventListener('click',()=>{
 document.querySelectorAll('.tb').forEach(x=>x.classList.remove('on'));b.classList.add('on');
 document.querySelectorAll('.tab').forEach(t=>t.style.display=(t.dataset.tab===b.dataset.t)?'block':'none');}));
document.querySelectorAll('.chart-wrap').forEach(w=>{
 const svg=w.querySelector('svg.gl'),tip=w.querySelector('.tip');if(!svg)return;const xh=svg.querySelector('.xh');
 svg.querySelectorAll('.hv').forEach(r=>{
  r.addEventListener('mouseenter',ev=>{const vb=svg.viewBox.baseVal,bb=svg.getBoundingClientRect(),wb=w.getBoundingClientRect();
   const x=+r.dataset.x;xh.setAttribute('x1',x);xh.setAttribute('x2',x);xh.setAttribute('visibility','visible');
   tip.textContent=r.dataset.tip;tip.style.display='block';
   tip.style.left=Math.min(Math.max((bb.left-wb.left)+x*bb.width/vb.width,120),wb.width-120)+'px';tip.style.top=(bb.top-wb.top+20)+'px';});
  r.addEventListener('mouseleave',()=>{tip.style.display='none';xh.setAttribute('visibility','hidden');});});});
document.querySelectorAll('.fl').forEach(f=>{const d=f.nextElementSibling;
 f.querySelectorAll('.fn').forEach(n=>n.addEventListener('click',()=>{f.querySelectorAll('.fn').forEach(x=>x.classList.remove('on'));
  n.classList.add('on');d.textContent=n.dataset.d;}));});
"""

HALAMAN = """<!DOCTYPE html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{judul}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&family=Playfair+Display:ital,wght@0,700;1,700&family=Space+Grotesk:wght@500;600;700&display=swap" rel="stylesheet">
<style>{css}</style></head><body>
<div class="tick-bar"><div class="live"><i></i>PASAR</div><div class="tick-w"><div class="tick-t">{ticker}</div></div></div>
<header><div class="hd">
 <div class="brand"><div class="logo"><div><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#38BDF8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="2 12 6 12 9 4 15 20 18 12 22 12"/></svg></div></div>
  <div><h1>DAILYBRIEF<span>SIGNAL EDITION</span></h1>
  <div class="meta"><span class="dot">●</span> Global &amp; Indonesia<i>|</i>{hari}, {tgl}<i>|</i>Pasar per {t_pasar}</div></div></div>
 <nav>{tombol}</nav></div></header>
<main>{demo}{isi}</main>
<footer><span>DAILYBRIEF — data Trading Economics, diolah DJSEF. {n} negara dan kawasan yang dipantau; median berbobot sama, bukan angka dunia.</span>
<span><a href="dashboard.html">Dasbor rinci</a> · <a href="infografis.html">Infografis A4</a> · <a href="status.html">Status pembaruan</a></span></footer>
<script>{js}</script></body></html>"""
