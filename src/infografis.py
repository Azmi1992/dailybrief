"""Infografis harian ekonomi global — satu halaman ringkas siap baca/cetak.

Pola tampilan mengikuti rujukan:
- McKinsey Global Economics Intelligence: judul berupa PESAN di setiap panel + baris sumber di bawahnya.
- WEF Chief Economists Outlook: angka besar berbentuk proporsi ("x dari y negara").
- IMF World Economic Outlook: tabel sekilas lintas negara yang definisinya diselaraskan.
- Bain Macro Trends: data dikelompokkan (Indonesia, pasar global, komoditas, makro).
- Visual Capitalist: satu pesan per panel, tanpa hiasan yang tidak membawa data.

Tidak memerlukan pustaka grafik: batang dan ikon dibuat dengan HTML/CSS, sehingga berkas kecil,
cepat dibuka, dan rapi saat dicetak ke PDF (A4).
"""
from __future__ import annotations

import html
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import yaml

from . import konfigurasi as K
from . import transformasi as T
from .kualitas import label_periode
from .laporan_html import Konteks

NAVY, KUNING, MERAH, HIJAU, ABU = "#0B2A5B", "#F2B705", "#d64545", "#1a8a5a", "#8a94a6"
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


# ------------------------------------------------------------------ util format Indonesia
def e(s) -> str:
    return html.escape(str(s))


def angka(x, d=2, tanda=False) -> str:
    """Format Indonesia: titik ribuan, koma desimal."""
    if x is None or pd.isna(x):
        return "n.a."
    s = f"{x:+,.{d}f}" if tanda else f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def tgl(t) -> str:
    t = pd.Timestamp(t)
    return f"{HARI[t.weekday()]}, {t.day} {BULAN[t.month - 1]} {t.year}"


def kap(t: str) -> str:
    return t[:1].upper() + t[1:] if t else t


def bln(t, fmt="%d %b %Y") -> str:
    """strftime dengan nama bulan Indonesia."""
    t = pd.Timestamp(t)
    s = t.strftime(fmt)
    for i, en in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]):
        s = s.replace(en, BULAN[i])
    return s


def per(t, f) -> str:
    s = label_periode(t, f)
    for en, idn in zip(["May", "Aug", "Oct", "Dec"], ["Mei", "Agu", "Okt", "Des"]):
        s = s.replace(en, idn)
    return s.replace("T", "TW", 1) if f == "Q" else s


def panah(v, naik_baik: bool | None = None) -> str:
    """Panah arah; warna hanya bila maknanya jelas (naik_baik True/False), selain itu abu-abu."""
    if v is None or pd.isna(v) or abs(v) < 1e-9:
        return f"<span class='pn' style='color:{ABU}'>●</span>"
    naik = v > 0
    warna = ABU if naik_baik is None else (HIJAU if naik == naik_baik else MERAH)
    return f"<span class='pn' style='color:{warna}'>{'▲' if naik else '▼'}</span>"


def kfg_infografis() -> dict:
    with open(K.CONFIG / "indikator.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["infografis"]


# ------------------------------------------------------------------ data pasar
class Pasar:
    def __init__(self, P: pd.DataFrame):
        self.P = P if isinstance(P, pd.DataFrame) else pd.DataFrame()
        if not self.P.empty:
            self.P = self.P.copy()
            self.P["_s"] = self.P["simbol"].astype(str).str.upper()

    def ambil(self, simbol: str) -> dict | None:
        if self.P.empty:
            return None
        r = self.P[self.P["_s"] == simbol.upper()]
        if r.empty:
            return None
        r = r.iloc[0]
        return {k: r.get(k) for k in ["simbol", "nama", "last", "ch_d", "pct_d", "ch_m", "pct_m", "pct_y", "tanggal",
                                      "satuan_harga", "diambil_utc", "pct_ytd", "yesterday", "lastWeek", "lastMonth",
                                      "lastYear", "startYear", "kelompok", "negara_id", "pct_w"]}

    def waktu(self):
        if self.P.empty or "tanggal" not in self.P:
            return None
        t = pd.to_datetime(self.P["tanggal"], errors="coerce", utc=True).dropna()
        return t.max() if len(t) else None


def nilai_vs_usd(simbol, pct):
    return float(T.nilai_domestik_vs_usd(simbol, pct)) if pct is not None and pd.notna(pct) else np.nan


# ------------------------------------------------------------------ komponen
def kartu_besar(judul, nilai, satuan, ubah_html, catatan, sorot=False) -> str:
    return (f"<div class='kb{' sorot' if sorot else ''}'><div class='kb-j'>{judul}</div>"
            f"<div class='kb-n'>{nilai}<span class='kb-s'>{satuan}</span></div>"
            f"<div class='kb-u'>{ubah_html}</div><div class='kb-c'>{catatan}</div></div>")


def batang(baris: list[dict], satuan: str, sorot: str | None, positif_hijau: bool | None) -> str:
    """baris: [{label, nilai, ket}] — batang horizontal berporos nol."""
    baris = [b for b in baris if b["nilai"] is not None and pd.notna(b["nilai"])]
    if not baris:
        return "<p class='kosong'>Data tidak tersedia.</p>"
    maks = max(abs(b["nilai"]) for b in baris) or 1
    out = []
    for b in sorted(baris, key=lambda x: x["nilai"], reverse=True):
        v = b["nilai"]
        lebar = 50 * abs(v) / maks
        if positif_hijau is None:
            warna = NAVY
        else:
            warna = HIJAU if (v >= 0) == positif_hijau else MERAH
        if b["label"] == sorot:
            warna = KUNING
        kiri = 50 if v >= 0 else 50 - lebar
        out.append(f"<div class='bt-b{' bt-s' if b['label'] == sorot else ''}' title='{e(b.get('ket', ''))}'>"
                   f"<div class='bt-l'>{e(b['label'])}</div><div class='bt-a'><div class='bt-0'></div>"
                   f"<div class='bt-x' style='left:{kiri:.1f}%;width:{max(lebar, 0.6):.1f}%;background:{warna}'></div></div>"
                   f"<div class='bt-v'>{angka(v, 2 if satuan == '%' else 0, True)}{'' if satuan == '%' else ' '}{satuan}</div></div>")
    return "<div class='bt'>" + "".join(out) + "</div>"


def panel(judul_pesan: str, label: str, isi: str, sumber: str, kelas="") -> str:
    return (f"<section class='pnl {kelas}'><div class='pnl-lbl'>{e(label)}</div><h3>{judul_pesan}</h3>{isi}"
            f"<div class='smbr'>Sumber: {sumber}</div></section>")


# ------------------------------------------------------------------ bangun
def bangun_infografis(D: dict, kelompok=None, cohort=True) -> str:
    k = Konteks(D, kelompok, cohort, 0)
    cfg = kfg_infografis()
    pas = Pasar(D.get("pasar"))
    NAMA = k.NAMA
    sekarang = datetime.now()
    t_pasar = pas.waktu()
    t_pasar_wib = bln(t_pasar + pd.Timedelta(hours=7), "%d %b %Y %H:%M") + " WIB" if t_pasar is not None else "n.a."
    sumber_te = "Trading Economics (pasar per " + t_pasar_wib + ")"

    # ---------------- Indonesia
    ri = cfg["indonesia"]
    rp, sbn, ihsg = pas.ambil(ri["rupiah"]), pas.ambil(ri["sbn10"]), pas.ambil(ri["ihsg"])
    bi = k.RINGKAS[(k.RINGKAS["negara_id"] == "IDN") & (k.RINGKAS["indikator_id"] == "policy")]
    pol = k.obs[(k.obs["negara_id"] == "IDN") & (k.obs["indikator_id"] == "policy")].sort_values("periode")
    bi_ubah = pol.assign(d=pol["nilai"].diff())
    bi_ubah = bi_ubah[bi_ubah["d"].fillna(0) != 0]
    kartu_ri = []
    sorotan = []
    if rp:
        v_rp = nilai_vs_usd(rp["simbol"], rp["pct_d"])
        kata = "menguat" if v_rp > 0 else ("melemah" if v_rp < 0 else "stagnan")
        kartu_ri.append(kartu_besar("Rupiah per USD", angka(rp["last"], 0), "",
                                    f"{panah(v_rp, True)} Rupiah {kata} {angka(abs(v_rp), 2)}% (harian)",
                                    f"Sebulan: {angka(nilai_vs_usd(rp['simbol'], rp['pct_m']), 2, True)}% · "
                                    f"Setahun: {angka(nilai_vs_usd(rp['simbol'], rp['pct_y']), 2, True)}%", True))
        sorotan.append(f"Rupiah {kata} {angka(abs(v_rp), 2)}% ke Rp{angka(rp['last'], 0)}/USD")
    else:
        kartu_ri.append(kartu_besar("Rupiah per USD", "n.a.", "", "", "Tidak tersedia"))
    if sbn:
        bps = 100 * sbn["ch_d"] if pd.notna(sbn["ch_d"]) else np.nan
        kartu_ri.append(kartu_besar("Yield SBN 10 tahun", angka(sbn["last"], 2), "%",
                                    f"{panah(bps, False)} {angka(bps, 0, True)} bps (harian)",
                                    f"Sebulan: {angka(100 * sbn['ch_m'] if pd.notna(sbn['ch_m']) else np.nan, 0, True)} bps · "
                                    "yield naik = biaya utang pemerintah lebih mahal", True))
        sorotan.append(f"yield SBN 10Y {'naik' if bps > 0 else 'turun'} {angka(abs(bps), 0)} bps ke {angka(sbn['last'], 2)}%")
    if ihsg:
        kartu_ri.append(kartu_besar("IHSG", angka(ihsg["last"], 0), "",
                                    f"{panah(ihsg['pct_d'], True)} {angka(ihsg['pct_d'], 2, True)}% (harian)",
                                    f"Sebulan: {angka(ihsg['pct_m'], 2, True)}% · Setahun: {angka(ihsg['pct_y'], 2, True)}%", True))
        sorotan.append(f"IHSG {'naik' if ihsg['pct_d'] > 0 else 'turun'} {angka(abs(ihsg['pct_d']), 2)}%")
    if not bi.empty:
        b = bi.iloc[0]
        ket = (f"Terakhir berubah {angka(100 * bi_ubah['d'].iloc[-1], 0, True)} bps ({bln(bi_ubah['periode'].iloc[-1], '%d %b %Y')})"
               if not bi_ubah.empty else "Tidak berubah dalam sampel")
        kartu_ri.append(kartu_besar("BI-Rate", angka(b["nilai_terakhir"], 2), "%", f"{panah(None)} {ket}",
                                    f"Inflasi IHK: {angka(k.RINGKAS[(k.RINGKAS.negara_id == 'IDN') & (k.RINGKAS.indikator_id == 'cpi_yoy')]['nilai_terakhir'].squeeze() if len(k.RINGKAS[(k.RINGKAS.negara_id == 'IDN') & (k.RINGKAS.indikator_id == 'cpi_yoy')]) else np.nan, 2)}% yoy", True))
    judul_ri = ("; ".join(sorotan[:3]) + ".") if sorotan else "Data pasar Indonesia belum tersedia."
    judul_ri = judul_ri[0].upper() + judul_ri[1:]
    p_ri = panel(judul_ri, "Indonesia hari ini", f"<div class='kb-grid'>{''.join(kartu_ri)}</div>",
                 f"{sumber_te}; BI-Rate dan inflasi: Trading Economics dari Bank Indonesia/BPS.", "ri")

    # ---------------- Pasar global
    tile, naik_n, turun_n = [], 0, 0
    for g in cfg["global"]:
        r = pas.ambil(g["simbol"])
        if not r:
            continue
        if g["jenis"] == "yield":
            ub = 100 * r["ch_d"] if pd.notna(r["ch_d"]) else np.nan
            txt, nilai = f"{angka(ub, 0, True)} bps", f"{angka(r['last'], 2)}%"
        else:
            ub = r["pct_d"]
            txt, nilai = f"{angka(ub, 2, True)}%", angka(r["last"], 2 if r["last"] < 1000 else 0)
            if "VIX" not in g["simbol"] and "DXY" not in g["simbol"]:
                naik_n += int(ub > 0); turun_n += int(ub < 0)
        tile.append(f"<div class='tl'><div class='tl-j'>{e(g['label'])}</div><div class='tl-n'>{nilai}</div>"
                    f"<div class='tl-u'>{panah(ub)} {txt}</div></div>")
    ust = pas.ambil("USGG10YR:IND"); vix = pas.ambil("VIX:IND"); dxy = pas.ambil("DXY:CUR")
    bag = []
    if naik_n + turun_n:
        bag.append(f"{naik_n} dari {naik_n + turun_n} indeks saham utama menguat")
    if ust is not None and pd.notna(ust["ch_d"]):
        bag.append(f"UST 10Y {angka(100 * ust['ch_d'], 0, True)} bps")
    if dxy is not None and pd.notna(dxy["pct_d"]):
        bag.append(f"dolar AS {'menguat' if dxy['pct_d'] > 0 else 'melemah'} {angka(abs(dxy['pct_d']), 2)}%")
    if vix is not None:
        bag.append(f"VIX {angka(vix['last'], 1)}")
    p_gl = panel(kap("; ".join(bag) + ".") if bag else "Data pasar global belum tersedia.", "Pasar global",
                 f"<div class='tl-grid'>{''.join(tile)}</div><p class='ctt'>Warna abu-abu: arah saja, bukan penilaian. "
                 "VIX, dolar AS, yield AS, dan saham AS saling berkaitan — bukan bukti yang berdiri sendiri.</p>",
                 sumber_te)

    # ---------------- Rupiah vs kawasan & yield 10Y
    kurs = []
    for s_ in cfg["mata_uang_kawasan"]:
        r = pas.ambil(s_)
        if r:
            kode = s_.split(":")[0].replace("USD", "")
            kurs.append({"label": kode, "nilai": nilai_vs_usd(s_, r["pct_d"]), "ket": f"{s_} {angka(r['last'], 2)}"})
    rank_txt = ""
    if kurs:
        urut = sorted([x for x in kurs if pd.notna(x["nilai"])], key=lambda x: x["nilai"], reverse=True)
        pos = next((i + 1 for i, x in enumerate(urut) if x["label"] == "IDR"), None)
        lemah = sum(1 for x in urut if x["nilai"] < 0)
        rank_txt = (f"{lemah} dari {len(urut)} mata uang kawasan melemah terhadap USD; rupiah di peringkat ke-{pos} "
                    f"dari {len(urut)} (peringkat 1 = paling menguat)."
                    if pos else f"{lemah} dari {len(urut)} mata uang kawasan melemah terhadap USD.")
    p_kurs = panel(rank_txt or "Data kurs belum tersedia.", "Mata uang kawasan",
                   batang(kurs, "%", "IDR", True) + "<p class='ctt'>Perubahan harian nilai mata uang terhadap USD "
                   "(+ = menguat). Kuning = rupiah.</p>", sumber_te, "setengah")

    ylist = []
    if not pas.P.empty:
        b = pas.P[(pas.P["kelompok"] == "biaya_pendanaan") & pas.P["negara_id"].isin(k.NEG)].copy()
        b = b[b["nama"].astype(str).str.strip().str.upper().str.endswith(" 10Y")]
        for _, r in b.groupby("negara_id").tail(1).iterrows():
            if pd.notna(r.get("ch_d")):
                ylist.append({"label": NAMA[r["negara_id"]], "nilai": 100 * r["ch_d"], "ket": f"{r['nama']} {angka(r['last'], 2)}%"})
    if ylist:
        naik = sum(1 for x in ylist if x["nilai"] > 0)
        j_y = f"Yield 10 tahun naik di {naik} dari {len(ylist)} pasar obligasi pemerintah hari ini."
    else:
        j_y = "Data yield belum tersedia."
    p_yield = panel(j_y, "Biaya pendanaan pemerintah", batang(ylist, "bps", "Indonesia", False)
                    + "<p class='ctt'>Perubahan harian yield 10 tahun (basis poin). Merah = yield naik (pendanaan lebih mahal).</p>",
                    sumber_te, "setengah")

    # ---------------- Komoditas
    kt, ringkas_k = [], []
    for c in cfg["komoditas"]:
        r = pas.ambil(c["simbol"])
        if not r:
            continue
        kt.append(f"<div class='km'><div class='km-p'>{e(c['peran'])}</div><div class='km-j'>{e(c['label'])}</div>"
                  f"<div class='km-n'>{angka(r['last'], 2 if r['last'] < 100 else 0)} <span>{e(r.get('satuan_harga') or '')}</span></div>"
                  f"<div class='km-u'>{panah(r['pct_d'])} {angka(r['pct_d'], 2, True)}% hari ini</div>"
                  f"<div class='km-m'>Sebulan {angka(r['pct_m'], 1, True)}% · Setahun {angka(r['pct_y'], 1, True)}%</div></div>")
        if pd.notna(r["pct_d"]):
            ringkas_k.append((c["label"], r["pct_d"]))
    if ringkas_k:
        terb = max(ringkas_k, key=lambda x: abs(x[1]))
        j_k = (f"{terb[0]} bergerak paling besar ({angka(terb[1], 2, True)}%); "
               f"{sum(1 for _, v in ringkas_k if v > 0)} dari {len(ringkas_k)} komoditas pilihan naik hari ini.")
    else:
        j_k = "Data komoditas belum tersedia."
    p_kom = panel(j_k, "Komoditas yang relevan bagi Indonesia", f"<div class='km-grid'>{''.join(kt)}</div>"
                  "<p class='ctt'>Kenaikan harga bermakna berbeda: menguntungkan ekspor (batu bara, CPO, nikel) tetapi "
                  "membebani impor dan subsidi (minyak, gandum). Karena itu tidak diberi warna baik/buruk.</p>", sumber_te)

    # ---------------- Tabel makro sekilas (gaya IMF WEO)
    def nilai(nid, iid):
        r = k.RINGKAS[(k.RINGKAS["negara_id"] == nid) & (k.RINGKAS["indikator_id"] == iid)]
        return (None, None, None) if r.empty else (r.iloc[0]["nilai_terakhir"], r.iloc[0]["periode_terakhir"], r.iloc[0]["frekuensi"])

    def mom(nid, iid):
        m = k.MOM_AKHIR[(k.MOM_AKHIR["negara_id"] == nid) & (k.MOM_AKHIR["indikator_id"] == iid)]
        return np.nan if m.empty else m.iloc[0]["momentum"]

    grup_urut = [("Indonesia", ["IDN"])]
    sisa = [n for n in k.NEG if n != "IDN"]
    for gname in ["Ekonomi besar", "Asia", "Komoditas"]:
        anggota = [n for n in sisa if gname in k.NG.set_index("id").loc[n, "kelompok"]]
        sisa = [n for n in sisa if n not in anggota]
        if anggota:
            grup_urut.append((gname if gname != "Komoditas" else "Eksportir komoditas", anggota))
    if sisa:
        grup_urut.append(("Lainnya", sisa))
    baris = []
    for gname, anggota in grup_urut:
        baris.append(f"<tr class='grp'><td colspan='6'>{e(gname)}</td></tr>")
        for nid in anggota:
            sel = [f"<td class='ng'>{e(NAMA[nid])}</td>"]
            for iid, naik_baik in [("gdp_yoy", True), ("cpi_yoy", None), ("core_yoy", None), ("unemp", False), ("policy", None)]:
                v, t_, f_ = nilai(nid, iid)
                if v is None:
                    sel.append("<td class='na'>–</td>")
                    continue
                arah = mom(nid, iid) if iid != "policy" else None
                if iid == "policy":
                    pol_ = k.obs[(k.obs.negara_id == nid) & (k.obs.indikator_id == "policy")].sort_values("periode")
                    dd = pol_["nilai"].diff()
                    dd = dd[dd.fillna(0) != 0]
                    arah = dd.iloc[-1] if len(dd) and pol_.loc[dd.index[-1], "periode"] >= pd.Timestamp.today() - pd.DateOffset(months=6) else 0
                    sub = (f"{angka(100 * arah, 0, True)} bps" if arah else "tetap") + " (6 bln)"
                else:
                    sub = per(t_, f_)
                sel.append(f"<td>{panah(arah, naik_baik)} <b>{angka(v, 1)}</b><span class='sub'>{e(sub)}</span></td>")
            baris.append(f"<tr class='{'idn' if nid == 'IDN' else ''}'>{''.join(sel)}</tr>")
    cpi_m = k.MOM_AKHIR[k.MOM_AKHIR["indikator_id"] == "cpi_yoy"]
    gdp_r = k.RINGKAS[k.RINGKAS["indikator_id"] == "gdp_yoy"]
    j_m = (f"Inflasi mereda di {int((cpi_m['momentum'] < 0).sum())} dari {len(cpi_m)} ekonomi; "
           f"PDB tumbuh positif di {int((gdp_r['nilai_terakhir'] > 0).sum())} dari {len(gdp_r)}.") if len(cpi_m) else "Data makro belum tersedia."
    tabel = ("<table class='mk'><thead><tr><th>Negara</th><th>PDB riil<br><span>% yoy</span></th>"
             "<th>Inflasi umum<br><span>% yoy</span></th><th>Inflasi inti<br><span>% yoy</span></th>"
             "<th>Pengangguran<br><span>%</span></th><th>Suku bunga kebijakan<br><span>%, perubahan 6 bln</span></th></tr>"
             f"</thead><tbody>{''.join(baris)}</tbody></table>"
             "<p class='ctt'>Angka = rilis terakhir masing-masing negara (periode di bawah angka). Panah = arah dibanding "
             "rata-rata tiga periode sebelumnya. Hijau/merah hanya untuk PDB dan pengangguran; arah inflasi dan suku bunga "
             "berwarna abu-abu karena maknanya bergantung pada sasaran dan siklus masing-masing negara.</p>")
    p_mk = panel(j_m, "Kondisi makro sekilas", tabel,
                 "Trading Economics, dari badan statistik dan bank sentral masing-masing; diolah.")

    # ---------------- Rilis terbaru (7 hari) dari waktu pembaruan seri di TE
    rilis_html = ""
    if "last_update" in k.obs and k.obs["last_update"].notna().any():
        lu = k.obs.dropna(subset=["last_update"]).copy()
        lu["lu"] = pd.to_datetime(lu["last_update"], errors="coerce", utc=True).dt.tz_localize(None)
        akhir = lu.sort_values("periode").groupby(["negara_id", "indikator_id"]).tail(2)
        terbaru = akhir.groupby(["negara_id", "indikator_id"]).agg(
            nilai=("nilai", "last"), sebelumnya=("nilai", "first"), periode=("periode", "last"),
            frekuensi=("frekuensi", "last"), lu=("lu", "max")).reset_index()
        terbaru = terbaru[terbaru["lu"] >= pd.Timestamp.utcnow().tz_localize(None) - pd.Timedelta(days=7)]
        terbaru = terbaru[terbaru["indikator_id"].isin(["gdp_yoy", "gdp_qoq", "cpi_yoy", "core_yoy", "ip_yoy", "rs_yoy",
                                                        "unemp", "policy", "biz_conf", "cons_conf", "pmi_mfg", "ppi_yoy"])]
        terbaru = terbaru.sort_values("lu", ascending=False).head(14)
        if len(terbaru):
            li = "".join(
                f"<tr class='{'idn' if r.negara_id == 'IDN' else ''}'><td>{bln(r.lu, '%d %b')}</td><td>{e(NAMA[r.negara_id])}</td>"
                f"<td>{e(k.INFO.loc[r.indikator_id, 'nama'])}</td><td>{e(per(r.periode, r.frekuensi))}</td>"
                f"<td><b>{angka(r.nilai, 2)}</b></td><td>{angka(r.sebelumnya, 2)}</td>"
                f"<td>{panah(r.nilai - r.sebelumnya)}</td></tr>" for r in terbaru.itertuples())
            rilis_html = panel(f"{len(terbaru)} pembaruan data makro dalam tujuh hari terakhir.", "Rilis data terbaru",
                               "<table class='rl'><thead><tr><th>Diperbarui</th><th>Negara</th><th>Indikator</th><th>Periode</th>"
                               f"<th>Terbaru</th><th>Sebelumnya</th><th></th></tr></thead><tbody>{li}</tbody></table>"
                               "<p class='ctt'>Tanggal = waktu pembaruan seri di Trading Economics (bisa sedikit berbeda dari jam "
                               "rilis resmi). Konsensus pasar tidak tersedia pada paket data ini.</p>",
                               "Trading Economics; diolah.")

    # ---------------- sorotan utama (paling atas)
    poin = []
    if rp:
        poin.append(f"<b>Rupiah</b> {('menguat' if nilai_vs_usd(rp['simbol'], rp['pct_d']) > 0 else 'melemah')} "
                    f"{angka(abs(nilai_vs_usd(rp['simbol'], rp['pct_d'])), 2)}% ke Rp{angka(rp['last'], 0)}/USD; "
                    + (rank_txt.split(';')[1].strip() if ';' in rank_txt else ""))
    if sbn and ust:
        poin.append(f"<b>Yield SBN 10Y</b> {angka(sbn['last'], 2)}% ({angka(100 * sbn['ch_d'], 0, True)} bps), "
                    f"selisih dengan UST 10Y {angka(100 * (sbn['last'] - ust['last']), 0)} bps.")
    if naik_n + turun_n:
        poin.append(f"<b>Pasar saham global</b>: {naik_n} dari {naik_n + turun_n} indeks utama menguat"
                    + (f"; IHSG {angka(ihsg['pct_d'], 2, True)}%." if ihsg else "."))
    if ringkas_k:
        poin.append(f"<b>Komoditas</b>: {j_k[0].lower() + j_k[1:] if not j_k[:3].isupper() else j_k}")
    if len(cpi_m):
        poin.append(f"<b>Makro</b>: {j_m}")
    sorot_html = "<ul>" + "".join(f"<li>{p}</li>" for p in poin) + "</ul>" if poin else ""

    peringatan = ""
    if D.get("mode") == "demo":
        peringatan = "<div class='demo'>MODE DEMO — angka sintetis untuk uji tampilan. Jangan dikutip.</div>"

    css = f"""
*{{box-sizing:border-box}} body{{margin:0;background:#e9edf3;font-family:'Segoe UI',Arial,sans-serif;color:#1d2433}}
.hal{{width:1120px;margin:18px auto;background:#fff;box-shadow:0 2px 14px rgba(11,42,91,.12)}}
header{{background:{NAVY};color:#fff;padding:22px 32px 18px;position:relative}}
header .lbl{{color:{KUNING};font-weight:700;letter-spacing:.12em;font-size:12px}}
header h1{{margin:4px 0 2px;font-size:30px;letter-spacing:-.01em}} header .tg{{color:#c9d3e6;font-size:14px}}
header .wkt{{position:absolute;right:32px;top:26px;text-align:right;color:#c9d3e6;font-size:12px;line-height:1.5}}
header .wkt b{{color:#fff;font-size:15px}}
.sorot{{background:#fbf6e3;border-left:6px solid {KUNING};padding:12px 32px 12px 26px}}
.sorot h2{{margin:0 0 4px;font-size:13px;letter-spacing:.1em;color:{NAVY}}}
.sorot ul{{margin:0;padding-left:18px;columns:2;column-gap:36px}} .sorot li{{margin:3px 0;font-size:13.5px;line-height:1.45;break-inside:avoid}}
.isi{{padding:10px 32px 18px;display:grid;grid-template-columns:1fr 1fr;gap:14px 22px}}
.pnl{{grid-column:1/-1;border-top:3px solid {NAVY};padding-top:8px}} .pnl.setengah{{grid-column:auto}}
.pnl-lbl{{font-size:11px;font-weight:700;letter-spacing:.12em;color:#7a8499;text-transform:uppercase}}
.pnl h3{{margin:2px 0 10px;font-size:17px;color:{NAVY};line-height:1.3}}
.smbr{{font-size:10.5px;color:#8a94a6;margin-top:6px;border-top:1px solid #eef1f5;padding-top:4px}}
.ctt{{font-size:11.5px;color:#5b6577;margin:6px 0 0}}
.kb-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}
.kb{{background:#f4f6fa;border-radius:8px;padding:12px 14px}} .kb.sorot{{background:#eef3fb;border-left:5px solid {KUNING}}}
.kb-j{{font-size:12.5px;color:#5b6577;font-weight:600}} .kb-n{{font-size:30px;font-weight:700;color:{NAVY};margin:2px 0}}
.kb-s{{font-size:15px;margin-left:2px;color:#5b6577}} .kb-u{{font-size:13px;font-weight:600}} .kb-c{{font-size:11.5px;color:#6b7487;margin-top:4px}}
.pn{{font-size:12px;margin-right:2px}}
.tl-grid{{display:grid;grid-template-columns:repeat(7,1fr);gap:8px}}
.tl{{border:1px solid #e3e7ef;border-radius:6px;padding:8px 10px}} .tl-j{{font-size:11.5px;color:#5b6577;height:30px}}
.tl-n{{font-size:18px;font-weight:700;color:{NAVY}}} .tl-u{{font-size:12.5px}}
.bt-b{{display:grid;grid-template-columns:120px 1fr 74px;align-items:center;font-size:12.5px;height:22px}}
.bt-b.bt-s{{font-weight:700;background:#fff8e0}} .bt-l{{padding-left:4px}} .bt-v{{text-align:right;padding-right:4px}}
.bt-a{{position:relative;height:13px}} .bt-0{{position:absolute;left:50%;top:-4px;bottom:-4px;border-left:1px solid #b9c1cf}}
.bt-x{{position:absolute;top:0;height:13px;border-radius:2px}}
.km-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}
.km{{border:1px solid #e3e7ef;border-radius:6px;padding:9px 12px}} .km-p{{font-size:10.5px;color:#a07a00;font-weight:700;text-transform:uppercase;letter-spacing:.05em}}
.km-j{{font-size:14px;font-weight:700;color:{NAVY}}} .km-n{{font-size:17px;font-weight:700}} .km-n span{{font-size:11px;color:#6b7487;font-weight:400}}
.km-u{{font-size:12.5px}} .km-m{{font-size:11px;color:#6b7487}}
table.mk,table.rl{{width:100%;border-collapse:collapse;font-size:12.5px}}
table.mk th,table.rl th{{text-align:left;color:{NAVY};border-bottom:2px solid {NAVY};padding:5px 6px;font-size:12px}}
table.mk th span{{font-weight:400;color:#6b7487;font-size:10.5px}}
table.mk td,table.rl td{{padding:4px 6px;border-bottom:1px solid #eef1f5}}
table.mk td .sub{{display:block;font-size:10px;color:#8a94a6}} table.mk td.ng{{font-weight:600;width:150px}}
tr.grp td{{background:#f4f6fa;font-size:11px;font-weight:700;color:#5b6577;letter-spacing:.08em;text-transform:uppercase}}
tr.idn td{{background:#fff8e0}} td.na{{color:#b9c1cf}}
.demo{{background:#fdecea;color:#8a1c1c;font-weight:700;padding:8px 32px}}
footer{{padding:10px 32px 18px;font-size:10.5px;color:#7a8499;border-top:1px solid #e3e7ef;line-height:1.5}}
.kosong{{color:#8a94a6;font-size:12px}}
@media print{{body{{background:#fff}} .hal{{box-shadow:none;margin:0;width:100%}} @page{{size:A4;margin:8mm}}
 .pnl{{break-inside:avoid}}}}
"""
    return f"""<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<title>Infografis Ekonomi Global Harian — {tgl(sekarang)}</title><style>{css}</style></head><body><div class="hal">
<header><div class="lbl">POKJA PERTUMBUHAN · DJSEF-BKF</div><h1>Monitor Ekonomi Global Harian</h1>
<div class="tg">{tgl(sekarang)}</div>
<div class="wkt">Data pasar per<br><b>{e(t_pasar_wib)}</b><br>{len(k.NEG)} negara/agregat dipantau</div></header>
{peringatan}
<div class="sorot"><h2>SOROTAN HARI INI</h2>{sorot_html}</div>
<div class="isi">{p_ri}{p_gl}{p_kurs}{p_yield}{p_kom}{p_mk}{rilis_html}</div>
<footer><b>Catatan.</b> Data aktual dari Trading Economics sebagai saluran data; sumber resmi asal (badan statistik, bank
sentral, bursa) tercatat di dashboard rinci. Perubahan harian dibandingkan penutupan sebelumnya; untuk pasar yang masih
berjalan, angka dapat berubah. Ringkasan dihasilkan otomatis dari data dan tidak memuat proyeksi. Dashboard rinci (tiga tab,
metode dan kualitas data): berkas Dashboard_Makro_Global_terbaru.html di folder yang sama. Dibangkitkan
{bln(sekarang, '%d %b %Y %H:%M')} · metode {e(k.PAR['versi_metode'])}.</footer>
</div></body></html>"""
