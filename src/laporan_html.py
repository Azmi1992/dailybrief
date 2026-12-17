"""Generator dashboard HTML mandiri (tiga tab) dari tabel baku `sumber.muat_*`.

Satu berkas .html berisi seluruh grafik Plotly (interaktif: hover, zoom, legenda), tabel,
ringkasan analitis, serta panel metode dan kualitas data per tab. Tidak memerlukan server.
"""
from __future__ import annotations

import html
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

from . import konfigurasi as K
from . import transformasi as T
from .kualitas import LABEL_FREK, label_periode, matriks_ketersediaan, ringkas_seri

NAVY, KUNING = "#0B2A5B", "#F2B705"
SERI = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MERAH, BIRU = "#ec4647", "#257de0"
DIVERGEN = [[0, MERAH], [0.5, "#efefef"], [1, BIRU]]
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"
HORIZON = {"w": "mingguan", "m": "bulanan", "y": "tahunan"}

_ID_FIG = [0]


# ====================================================================== util
def fmt(x, d=1, tanda=False):
    if x is None or pd.isna(x):
        return "n.a."
    return f"{x:+.{d}f}" if tanda else f"{x:.{d}f}"


def e(s) -> str:
    return html.escape(str(s))


def rentang_waktu(fig: go.Figure, akhir=None, tahun_awal_tampil: int = 10) -> go.Figure:
    """Tombol 1T/5T/10T/20T/Semua + penggeser; tampilan awal 10 tahun terakhir, sejarah penuh tetap ada."""
    fig.update_xaxes(rangeselector=dict(buttons=[
        dict(count=1, label="1T", step="year", stepmode="backward"),
        dict(count=5, label="5T", step="year", stepmode="backward"),
        dict(count=10, label="10T", step="year", stepmode="backward"),
        dict(count=20, label="20T", step="year", stepmode="backward"),
        dict(step="all", label="Semua")], x=0, y=1.02, font=dict(size=11), bgcolor="#eef1f7", activecolor=KUNING),
        rangeslider=dict(visible=True, thickness=0.06))
    if akhir is not None and tahun_awal_tampil:
        fig.update_xaxes(range=[pd.Timestamp(akhir) - pd.DateOffset(years=tahun_awal_tampil),
                                pd.Timestamp(akhir) + pd.DateOffset(days=45)])
    return fig


def tata_letak(fig: go.Figure, tinggi=360, judul=None) -> go.Figure:
    fig.update_layout(height=tinggi, margin=dict(l=10, r=14, t=46 if judul else 14, b=10),
                      paper_bgcolor="white", plot_bgcolor="white", font=dict(color=INK, size=12,
                      family="Segoe UI, Arial, sans-serif"),
                      title=dict(text=f"<b>{judul}</b>", font=dict(size=14, color=NAVY), x=0.01) if judul else None,
                      legend=dict(orientation="h", y=-0.15, font=dict(color=INK2)), hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(gridcolor=GRID, linecolor="#c2c2c2", tickfont=dict(color=INK2))
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#c2c2c2", tickfont=dict(color=INK2))
    return fig


def fig_html(fig: go.Figure) -> str:
    _ID_FIG[0] += 1
    return fig.to_html(full_html=False, include_plotlyjs=False, div_id=f"g{_ID_FIG[0]}",
                       config={"displayModeBar": False, "responsive": True})


def tabel_html(df: pd.DataFrame, kelas="tbl") -> str:
    if df is None or df.empty:
        return "<p class='kecil'>Tidak ada data.</p>"
    return df.to_html(index=False, classes=kelas, border=0, na_rep="n.a.", escape=True)


def ringkasan(kalimat: list[str]) -> str:
    isi = "".join(f"<li>{k}</li>" for k in kalimat) or "<li>Belum ada data untuk cakupan ini.</li>"
    return f"<div class='ringkasan'><ul>{isi}</ul></div>"


def info(teks: str) -> str:
    return f"<div class='info'>{e(teks)}</div>"


def pemilih(grup: str, opsi: list[tuple[str, str]], label: str) -> str:
    """Dropdown yang menampilkan <div data-grup=grup data-nilai=...> yang dipilih."""
    o = "".join(f"<option value='{e(v)}'>{e(t)}</option>" for v, t in opsi)
    return (f"<label class='pemilih'>{e(label)} <select onchange=\"pilih('{grup}', this.value)\">{o}</select></label>")


def panel(grup: str, nilai: str, isi: str, aktif: bool) -> str:
    return f"<div class='panel-pilih' data-grup='{grup}' data-nilai='{e(nilai)}' style='display:{'block' if aktif else 'none'}'>{isi}</div>"


# ====================================================================== konteks
class Konteks:
    def __init__(self, D: dict, kelompok: list[str] | None, cohort: bool, tahun_mulai: int):
        self.D = D
        self.NG, self.IND, self.PAR = K.negara(), K.indikator(), K.parameter()
        self.INFO = self.IND.set_index("id")
        self.NAMA = dict(zip(self.NG["id"], self.NG["nama"]))
        ng = self.NG
        if kelompok:
            ng = ng[ng["kelompok"].apply(lambda k: any(x in kelompok for x in k))]
        if cohort:
            ng = ng[ng["cohort_tetap"]]
        self.NEG = ng["id"].tolist()
        self.tahun_mulai = tahun_mulai
        obs = T.setarakan_qoq(D["obs"], D["meta"])
        obs["periode"] = pd.to_datetime(obs["periode"])
        self.obs = obs[obs["negara_id"].isin(self.NEG)]
        self.MOM = T.tabel_momentum(self.obs, self.IND)
        self.RINGKAS = ringkas_seri(self.obs)
        meta = D["meta"] if isinstance(D["meta"], pd.DataFrame) and not D["meta"].empty else pd.DataFrame()
        self.SA_QOQ = {}
        if "penyesuaian" in meta:
            q = meta[meta["indikator_id"] == "gdp_qoq"]
            self.SA_QOQ = {n: ("SA" if any(t.strip().upper() in ("SA", "SAAR") for t in str(a).replace(";", ",").split(","))
                               or str(a).lower().startswith("demo") else "")
                           for n, a in zip(q["negara_id"], q["penyesuaian"].fillna(""))}
        self.MOM_AKHIR = (self.MOM.dropna(subset=["momentum"]).sort_values("periode")
                          .groupby(["negara_id", "indikator_id"]).tail(1))

    def bawaan(self, iid, n=5):
        ada = set(self.obs.loc[self.obs["indikator_id"] == iid, "negara_id"])
        urut = (["IDN"] if "IDN" in self.NEG else []) + [x for x in self.NEG if x != "IDN"]
        return [x for x in urut if x in ada][:n]


# ====================================================================== komponen
def heatmap(k: Konteks, ids: list[str], judul: str, warna_arah=True) -> str:
    if k.RINGKAS.empty:
        return info("Belum ada data untuk peta ini.")
    z, teks, hover = [], [], []
    for nid in k.NEG:
        rz, rt, rh = [], [], []
        for iid in ids:
            i = k.INFO.loc[iid]
            r = k.RINGKAS[(k.RINGKAS["negara_id"] == nid) & (k.RINGKAS["indikator_id"] == iid)]
            m = k.MOM_AKHIR[(k.MOM_AKHIR["negara_id"] == nid) & (k.MOM_AKHIR["indikator_id"] == iid)]
            if r.empty:
                rz.append(np.nan); rt.append("—"); rh.append(f"{i['nama']} · {k.NAMA[nid]}<br>Tidak tersedia"); continue
            r = r.iloc[0]
            catat_sa = ""
            if iid == "gdp_qoq" and k.SA_QOQ.get(nid, "") == "":
                catat_sa = "<br><i>Status penyesuaian musiman tidak tercantum di metadata TE — tidak diwarnai, verifikasi dulu.</i>"
                m = m.iloc[0:0]
            rz.append(m["skor_arah" if warna_arah else "momentum"].iloc[0] if not m.empty else np.nan)
            usang = " ⚠" if r["freshness"] == "usang" else ""
            if iid == "gdp_qoq" and k.SA_QOQ.get(nid, "") == "":
                usang += " ?SA"
            rt.append(f"{fmt(r['nilai_terakhir'])}<br><span style='font-size:9px'>"
                      f"{label_periode(r['periode_terakhir'], r['frekuensi'])}{usang}</span>")
            mm = m["momentum"].iloc[0] if not m.empty else np.nan
            rh.append(f"{i['nama']} · {k.NAMA[nid]}<br>Nilai: {fmt(r['nilai_terakhir'], 2)} {i['satuan']}"
                      f"<br>Periode: {label_periode(r['periode_terakhir'], r['frekuensi'])} ({r['freshness']})"
                      f"<br>Momentum: {fmt(mm, 2, True)} {T.satuan_momentum(i['konsep'])}{catat_sa}")
        z.append(rz); teks.append(rt); hover.append(rh)
    z = np.array(z, dtype=float)
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        skala = np.nanmax(np.abs(z), axis=0)
    skala[~np.isfinite(skala) | (skala == 0)] = 1
    fig = go.Figure(go.Heatmap(z=z / skala, x=[k.INFO.loc[i, "nama"] for i in ids], y=[k.NAMA[n] for n in k.NEG],
                               text=teks, texttemplate="%{text}", customdata=hover,
                               hovertemplate="%{customdata}<extra></extra>", colorscale=DIVERGEN, zmin=-1, zmax=1,
                               xgap=2, ygap=2, showscale=False, textfont=dict(size=11, color=INK)))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="top", tickangle=0)
    tata_letak(fig, 100 + 30 * len(k.NEG), judul)
    fig.update_layout(plot_bgcolor="#f3f3f3", margin=dict(t=84))
    cat = ("Teks sel = nilai terakhir dan periode referensinya (⚠ = usang menurut batas frekuensi). "
           + ("Warna = arah momentum terhadap aktivitas (biru menguat, merah melemah), diskalakan per kolom; "
              if warna_arah else "Warna = arah perubahan (biru naik, merah turun), diskalakan per kolom — bukan penilaian baik/buruk; ")
           + "abu-abu = tidak tersedia, tidak dihitung sebagai stagnan."
           + (" ?SA = status penyesuaian musiman PDB qoq tidak tercantum di metadata TE (mis. qoq BPS tidak disesuaikan "
              "musiman), sehingga selnya tidak diwarnai." if "gdp_qoq" in ids else ""))
    return fig_html(fig) + f"<p class='kecil'>{e(cat)}</p>"


def garis_multi(k: Konteks, ids: list[str], grup: str, acuan_nol=False, langkah=False, judul_awal="") -> str:
    """Satu grafik per indikator (dipilih lewat dropdown). Negara bawaan tampil; lainnya klik legenda."""
    blok, opsi = [], []
    for j, iid in enumerate(ids):
        i = k.INFO.loc[iid]
        d = k.obs[(k.obs["indikator_id"] == iid) & (k.obs["periode"].dt.year >= (k.tahun_mulai or 0))]
        if d.empty:
            isi = info(f"{i['nama']}: tidak ada data.")
        else:
            fig = go.Figure()
            bawa = k.bawaan(iid)
            urut = bawa + [n for n in k.NEG if n not in bawa]
            for c, nid in enumerate(urut):
                g = d[d["negara_id"] == nid]
                if g.empty:
                    continue
                fig.add_trace(go.Scatter(x=g["periode"], y=g["nilai"], name=k.NAMA[nid], mode="lines",
                                         visible=True if nid in bawa else "legendonly",
                                         line=dict(width=2, color=SERI[c % 8] if c < 8 else "#9aa0a6",
                                                   shape="hv" if langkah else "linear"),
                                         hovertemplate=f"{k.NAMA[nid]}: %{{y:.2f}} {i['satuan']}<extra></extra>"))
            ac = i["acuan"] if pd.notna(i["acuan"]) else (0 if acuan_nol else None)
            if ac is not None:
                fig.add_hline(y=ac, line=dict(color="#999", dash="dot", width=1))
            fig.update_layout(hovermode="x unified")
            fig.update_yaxes(title=dict(text=i["satuan"], font=dict(color=INK2)))
            tata_letak(fig, 450, f"{judul_awal}{i['nama']}")
            rentang_waktu(fig, d["periode"].max(), 0 if k.tahun_mulai else 10)
            fig.update_layout(margin=dict(t=78, b=40), legend=dict(y=-0.42, yanchor="top"), height=520)
            awal = d.groupby("negara_id")["periode"].min()
            isi = fig_html(fig) + (f"<p class='kecil'>Seri ditarik sejak observasi pertama: data negara tercepat mulai "
                                   f"{awal.min():%Y}, tersingkat mulai {awal.max():%Y}. Tampilan awal 10 tahun terakhir — "
                                   "pakai tombol <b>Semua</b> atau penggeser di bawah grafik untuk sejarah penuh.</p>")
            isi += f"<p class='kecil'>{e(i['catatan'])} Klik nama negara di legenda untuk menampilkan/menyembunyikan.</p>"
            if iid == "gdp_qoq" and k.obs.loc[k.obs["indikator_id"] == "gdp_qoq", "dikonversi"].any():
                dk = k.obs.loc[(k.obs["indikator_id"] == "gdp_qoq") & k.obs["dikonversi"], "negara_id"].unique()
                isi += f"<p class='kecil'>Dikonversi dari qoq annualised (SAAR) ke qoq biasa: {e(', '.join(k.NAMA[x] for x in dk))}.</p>"
        blok.append(panel(grup, iid, isi, j == 0))
        opsi.append((iid, i["nama"]))
    return (pemilih(grup, opsi, "Seri:") if len(ids) > 1 else "") + "".join(blok)


def bar_h(df: pd.DataFrame, x: str, y: str, judul: str, judul_x: str, positif_biru=True, hover_extra=None) -> str:
    if df.empty:
        return info(f"{judul}: tidak ada data.")
    d = df.sort_values(x)
    pos = d[x] >= 0
    warna = np.where(pos, BIRU if positif_biru else MERAH, MERAH if positif_biru else BIRU)
    fig = go.Figure(go.Bar(x=d[x], y=d[y], orientation="h", marker=dict(color=warna, line=dict(width=0)),
                           customdata=d[hover_extra] if hover_extra else None,
                           hovertemplate="%{y}: %{x:+.2f}" + ("<br>%{customdata}" if hover_extra else "") + "<extra></extra>"))
    fig.update_xaxes(title=dict(text=judul_x, font=dict(color=INK2)))
    return fig_html(tata_letak(fig, max(340, 70 + 22 * len(d)), judul))


def panel_kualitas(k: Konteks, ids: list[str]) -> str:
    m = matriks_ketersediaan(k.obs, k.D["meta"])
    m = m[m["indikator_id"].isin(ids) & m["negara_id"].isin(k.NEG)]
    if m.empty:
        return ""
    tab = m.pivot(index="negara_id", columns="indikator_id", values="freshness")
    tab = tab[[c for c in ids if c in tab.columns]]
    tab.columns = [k.INFO.loc[c, "nama"] for c in tab.columns]
    tab.index = [k.NAMA[x] for x in tab.index]
    tab = tab.reset_index().rename(columns={"index": "Negara"})
    kol = [c for c in ["negara_id", "indikator_id", "sumber_asal", "url_sumber", "satuan_te", "frekuensi_te",
                       "penyesuaian", "simbol", "periode_terakhir", "n_obs", "last_update", "diambil_utc"] if c in m]
    meta = m[kol].assign(negara_id=m["negara_id"].map(k.NAMA), indikator_id=m["indikator_id"].map(k.INFO["nama"]))
    if "periode_terakhir" in meta:
        meta["periode_terakhir"] = pd.to_datetime(meta["periode_terakhir"]).dt.strftime("%Y-%m-%d")
    batas = ", ".join(f"{LABEL_FREK[a]} {b} hari" for a, b in k.PAR["freshness"].items())
    return (f"<h4>Kelengkapan dan freshness</h4><p class='kecil'>Batas usang per frekuensi: {e(batas)}.</p>"
            + tabel_html(tab, "tbl status") + "<h4>Metadata seri (sumber asal, simbol, waktu)</h4>"
            + f"<div class='gulir'>{tabel_html(meta)}</div>")


# ====================================================================== TAB 1
def tab_siklus(k: Konteks) -> str:
    INFO, NAMA, ap = k.INFO, k.NAMA, k.PAR["breadth"]["cakupan_minimum_persen"]
    br = {iid: T.ringkas_breadth_snapshot(T.snapshot_terbaru(k.MOM, iid, k.NEG), len(k.NEG))
          for iid in ["ip_yoy", "rs_yoy", "biz_conf"]}
    rmn = T.ringkasan_momentum_negara(k.MOM_AKHIR, k.IND)

    kal = []
    for iid, b in br.items():
        nama = INFO.loc[iid, "nama"]
        if b["n_layak"] == 0:
            kal.append(f"{nama}: belum ada momentum yang memenuhi syarat.")
        elif b["cakupan_persen"] < ap:
            kal.append(f"{nama}: cakupan {b['n_layak']}/{b['n_cohort']} negara di bawah ambang publikasi {ap}% — "
                       "ringkasan breadth tidak ditampilkan.")
        else:
            kal.append(f"{nama}: momentum membaik di <b>{b['n_positif']} dari {b['n_layak']}</b> negara "
                       f"({b['breadth']:.0f}%), data {label_periode(b['periode_min'], 'M')}–{label_periode(b['periode_maks'], 'M')}.")
    pmi = k.RINGKAS[k.RINGKAS["indikator_id"] == "pmi_mfg"]
    if len(pmi) < len(k.NEG) * ap / 100:
        kal.append(f"PMI manufaktur hanya tersedia untuk {len(pmi)} dari {len(k.NEG)} negara pada paket data ini "
                   "(PMI S&P Global berlisensi terpisah); keluasan siklus dari survei dibaca lewat kepercayaan bisnis nasional.")
    elif not pmi.empty:
        kal.append(f"PMI manufaktur di atas 50 (persepsi ekspansi) di <b>{int((pmi['nilai_terakhir'] > 50).sum())} dari "
                   f"{len(pmi)}</b> negara pada rilis terakhir masing-masing.")
    r_ok = rmn.dropna(subset=["ringkasan"])
    if len(r_ok):
        atas = r_ok[r_ok["ringkasan"] > 0].nlargest(3, "ringkasan")["negara_id"].map(NAMA).tolist()
        bawah = r_ok[r_ok["ringkasan"] < 0].nsmallest(3, "ringkasan")["negara_id"].map(NAMA).tolist()
        kal.append(f"Momentum paling konsisten menguat: {', '.join(atas) or 'tidak ada'}; melemah: "
                   f"{', '.join(bawah) or 'tidak ada'} (ringkasan baseline bobot sama per kelompok, bukan proyeksi; "
                   f"{len(r_ok)} negara dengan ≥ 2 kelompok data).")

    kartu = ""
    for iid, b in br.items():
        nilai = "n.a." if b["n_layak"] == 0 or b["cakupan_persen"] < ap else f"{b['breadth']:.0f}%"
        kartu += (f"<div class='kartu'><div class='k-label'>Breadth momentum · {e(INFO.loc[iid, 'nama'])}</div>"
                  f"<div class='k-nilai'>{nilai}</div><div class='k-sub'>{b['n_positif']}/{b['n_layak']} negara layak · "
                  f"cohort {b['n_cohort']} · {label_periode(b['periode_min'], 'M')}–{label_periode(b['periode_maks'], 'M')}</div></div>")

    # breadth periode sama — satu grafik per indikator, dropdown
    bl, opsi = [], []
    for j, iid in enumerate(["ip_yoy", "rs_yoy", "biz_conf", "cons_conf", "pmi_mfg", "unemp"]):
        bt = T.breadth_periode_sama(k.MOM, iid, k.NEG)
        if not bt.empty:
            bt = bt[pd.to_datetime(bt["periode"]).dt.year >= (k.tahun_mulai or 0)]
        if bt.empty:
            isi = info("Tidak ada data breadth.")
        else:
            layak = bt["cakupan_persen"] >= ap
            fig = go.Figure(go.Scatter(x=bt["periode"], y=bt["breadth"].where(layak), mode="lines",
                                       line=dict(color=BIRU, width=2),
                                       customdata=np.c_[bt["n_positif"], bt["n_layak"], bt["n_cohort"]],
                                       hovertemplate="%{x|%b %Y}: %{y:.0f}%<br>%{customdata[0]}/%{customdata[1]} layak · "
                                                     "cohort %{customdata[2]}<extra></extra>"))
            fig.add_hline(y=50, line=dict(color="#999", dash="dot", width=1))
            fig.update_yaxes(range=[0, 100], title=dict(text="% negara dengan momentum membaik", font=dict(color=INK2)))
            tata_letak(fig, 400, f"Breadth momentum (periode sama) — {INFO.loc[iid, 'nama']}")
            rentang_waktu(fig, bt["periode"].max(), 0 if k.tahun_mulai else 10)
            fig.update_layout(margin=dict(t=78))
            isi = fig_html(fig)
        bl.append(panel("breadth", iid, isi, j == 0))
        opsi.append((iid, INFO.loc[iid, "nama"]))
    breadth_html = pemilih("breadth", opsi, "Breadth untuk:") + "".join(bl) + (
        f"<p class='kecil'>Garis terputus bila cakupan &lt; {ap}% cohort. Breadth berbobot sama menjelaskan sebaran "
        "antarnegara, bukan laju PDB dunia.</p>")

    r = rmn.dropna(subset=["ringkasan"]).assign(nama=lambda d: d["negara_id"].map(NAMA))
    rm_html = bar_h(r, "ringkasan", "nama", "Ringkasan momentum per negara (baseline)",
                    "−1 semua melemah · +1 semua menguat", hover_extra="kelompok") if len(r) else info("Ringkasan momentum belum dapat dihitung.")
    tanpa = rmn[rmn["ringkasan"].isna()]["negara_id"].map(NAMA).tolist()
    if tanpa:
        rm_html += f"<p class='kecil'>Tidak dihitung (&lt; 2 kelompok data): {e(', '.join(tanpa))}.</p>"

    metode = rf"""
<p><b>Landasan.</b> Pembacaan siklus memisahkan <i>posisi</i> (di atas/bawah acuan) dari <i>arah</i> (momentum), mengikuti
tradisi indeks difusi dan <i>growth cycle</i>. OECD membedakan perlambatan siklus pertumbuhan dari resesi dalam arti penurunan
level aktivitas (<a href="https://www.oecd.org/en/data/datasets/oecd-composite-leading-indicators-clis.html">OECD CLI</a>).
Indeks difusi lintas seri dipakai untuk membaca keluasan perubahan (Stekler &amp; Zhao, 2020,
<a href="https://doi.org/10.1007/s41549-020-00046-y">DOI</a>); basis data indikator global dibahas Grossman, Mack &amp;
Martínez-García (2014, <a href="https://doi.org/10.3233/JEM-140391">DOI</a>).</p>
<p><b>Momentum.</b> Level indeks riil SA: m<sub>t</sub> = 100 × [rata-rata(x<sub>t</sub>..x<sub>t−2</sub>) /
rata-rata(x<sub>t−3</sub>..x<sub>t−5</sub>) − 1]. Seri laju/tingkat/difusi: selisih rata-rata tiga bulan (pp/poin).
Triwulanan: perubahan terhadap triwulan sebelumnya. Tidak dihitung melintasi celah data.</p>
<p><b>Breadth.</b> B<sub>t</sub> = 100 × #negara momentum positif / #negara memenuhi syarat. Dua produk: <i>periode sama</i>
(grafik) dan <i>snapshot terbaru</i> (kartu; periode antarnegara dapat berbeda, rentangnya ditampilkan). PMI tidak menggantikan
produksi yang belum rilis.</p>
<p><b>Survei.</b> PMI S&amp;P Global tidak tercakup paket data ini (hanya sebagian negara). Kepercayaan bisnis dan konsumen nasional
dipakai sebagai ukuran survei <i>tersendiri</i>: skalanya berbeda antarnegara (indeks difusi, saldo bersih, indeks 100), sehingga hanya
arah perubahannya yang dibandingkan — bukan level, dan bukan pengganti PMI.</p>
<p><b>Ringkasan momentum</b> = rata-rata tanda momentum dalam kelompok (produksi/permintaan/survei/tenaga kerja), lalu antar
kelompok dengan bobot sama — baseline transparan untuk diuji, bukan leading indicator, output gap, atau probabilitas resesi.
Seri <code>masuk_skor: false</code> (PDB, ekspor nominal) tampil sebagai informasi.</p>
<p><b>Parameter kandidat</b> (belum dikalibrasi): jendela 3 bulan, ambang netral 0, ambang publikasi cakupan {ap}%.</p>"""

    return (f"<h2>Siklus Ekonomi</h2><p class='sub'>Growth &amp; Business Cycle — ekonomi mana yang menguat atau melemah, "
            f"dan seberapa luas perubahannya?</p>{ringkasan(kal)}<div class='kartu-baris'>{kartu}</div>"
            + heatmap(k, ["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "biz_conf", "cons_conf", "pmi_mfg", "unemp"],
                      "Peta momentum lintas negara")
            + f"<div class='dua'><div>{breadth_html}</div><div>{rm_html}</div></div>"
            + garis_multi(k, ["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "biz_conf", "cons_conf", "pmi_mfg", "unemp", "exp_yoy"], "g1",
                          judul_awal="Perbandingan — ")
            + f"<details><summary>Metode dan kualitas data — Siklus Ekonomi</summary>{metode}"
            + panel_kualitas(k, ["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "biz_conf", "cons_conf", "pmi_mfg", "pmi_svc",
                                 "unemp", "exp_yoy"])
            + "</details>")


# ====================================================================== TAB 2
def tab_inflasi(k: Konteks) -> str:
    INFO, NAMA = k.INFO, k.NAMA
    cpi_m = k.MOM_AKHIR[k.MOM_AKHIR["indikator_id"] == "cpi_yoy"]
    core_m = k.MOM_AKHIR[k.MOM_AKHIR["indikator_id"] == "core_yoy"]
    pol = k.obs[k.obs["indikator_id"] == "policy"].sort_values("periode")
    kep = []
    for nid, g in pol.groupby("negara_id"):
        g = g.assign(d=g["nilai"].diff())
        ubah = g[g["d"].fillna(0) != 0]
        last = g.iloc[-1]
        u = ubah.iloc[-1] if not ubah.empty else None
        kep.append({"negara_id": nid, "suku_bunga": last["nilai"],
                    "perubahan_terakhir": 0.0 if u is None else u["d"],
                    "tanggal_perubahan": pd.NaT if u is None else u["periode"]})
    kep = pd.DataFrame(kep)
    enam = pd.Timestamp.today() - pd.DateOffset(months=6)

    kal = []
    if len(cpi_m):
        kal.append(f"Inflasi umum (yoy) menurun dibanding rata-rata tiga bulan sebelumnya di <b>{int((cpi_m['momentum'] < 0).sum())} "
                   f"dari {len(cpi_m)}</b> negara — disinflasi melebar bila proporsi ini naik; perlu dibaca bersama momentum "
                   "mtm SA karena base effects.")
    if len(core_m):
        kal.append(f"Inflasi inti menurun di <b>{int((core_m['momentum'] < 0).sum())} dari {len(core_m)}</b> negara "
                   "(definisi inti berbeda antarnegara).")
    if len(kep):
        baru = kep[kep["tanggal_perubahan"] >= enam]
        kal.append(f"Dalam enam bulan terakhir: <b>{int((baru['perubahan_terakhir'] < 0).sum())}</b> bank sentral memangkas, "
                   f"<b>{int((baru['perubahan_terakhir'] > 0).sum())}</b> menaikkan, sisanya menahan suku bunga kebijakan "
                   f"(dari {len(kep)} dengan data).")

    tabel_kep = ""
    if len(kep):
        cp = k.RINGKAS[k.RINGKAS["indikator_id"] == "cpi_yoy"].set_index("negara_id")
        kep["inflasi"] = kep["negara_id"].map(cp["nilai_terakhir"])
        kep["per_inf"] = kep["negara_id"].map(cp["periode_terakhir"])
        tampil = pd.DataFrame({
            "Negara": kep["negara_id"].map(NAMA), "Suku bunga (%)": kep["suku_bunga"].round(2),
            "Perubahan terakhir (bps)": (kep["perubahan_terakhir"] * 100).round(0),
            "Berlaku": kep["tanggal_perubahan"].dt.strftime("%b %Y").fillna("tidak berubah dlm sampel"),
            "Inflasi yoy (%)": kep["inflasi"].round(2),
            "Periode inflasi": [label_periode(p, "M") for p in kep["per_inf"]],
            "Bunga riil ex post (pp)": (kep["suku_bunga"] - kep["inflasi"]).round(2)})
        tabel_kep = ("<h3>Respons kebijakan</h3><p class='kecil'>Bunga riil <i>ex post</i> = suku bunga kebijakan − inflasi yoy "
                     "terkini; pendekatan kasar, bukan <i>real policy stance</i> atau selisih terhadap r-star.</p>"
                     + tabel_html(tampil))

    kj = T.kejutan(k.D["kalender"])
    kj_html = "<h3>Kejutan rilis terhadap konsensus</h3>"
    if kj.empty:
        kj_html += info("Kalender rilis tidak tersedia pada akses ini.")
    else:
        kj = kj[kj["negara_id"].isin(k.NEG) & (kj["tanggal_rilis_utc"] <= pd.Timestamp.now(tz="UTC").tz_localize(None))]
        ada = [x for x in ["cpi_yoy", "core_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "unemp", "gdp_qoq"] if x in set(kj["indikator_id"])]
        bl = []
        for j, iid in enumerate(ada):
            a = kj[kj["indikator_id"] == iid].sort_values("tanggal_rilis_utc").groupby("negara_id").tail(1)
            t = pd.DataFrame({"Negara": a["negara_id"].map(NAMA), "Rilis": a["tanggal_rilis_utc"].dt.strftime("%d %b %Y"),
                              "Referensi": a["referensi"], "Aktual": a["aktual"], "Konsensus": a["konsensus"],
                              "Kejutan": a["kejutan"].round(2), "Kejutan terstandar": a["kejutan_std"].round(2),
                              "TEForecast (terpisah)": a["teforecast"]}).sort_values("Negara")
            bl.append(panel("kj", iid, tabel_html(t), j == 0))
        kj_html += (pemilih("kj", [(x, INFO.loc[x, "nama"]) for x in ada], "Indikator:") + "".join(bl)
                    + "<p class='kecil'>Kejutan inflasi positif = di atas ekspektasi, bukan kabar baik. Konsensus kosong → n.a., "
                    "tidak diganti TEForecast. Kejutan terstandar memerlukan ≥ "
                    f"{k.PAR['kejutan']['minimum_rilis_historis']} rilis terdahulu. Nilai aktual kalender dapat sudah direvisi; "
                    "vintage rilis pertama terkumpul dari snapshot sejak sistem berjalan.</p>")

    metode = """
<p><b>Landasan.</b> Inflasi yoy dibaca bersama momentum jangka pendek untuk memisahkan base effects dari tekanan harga baru.
Respons kebijakan dibaca dari level, perubahan keputusan, dan tanggal berlaku; level nominal saja tidak menentukan ketat-longgarnya
stance lintas negara karena instrumen, rezim, dan suku bunga netral berbeda.</p>
<p><b>Kejutan.</b> Surprise = aktual rilis pertama − konsensus yang dibekukan sebelum rilis; standardisasi memakai SD kejutan
rilis terdahulu saja (tanpa look-ahead). Berbeda dari <i>news</i> model (aktual − ekspektasi bersyarat model); indeks kejutan
bergulir dapat berubah karena rilis lama keluar dari jendela (Scotti, 2016, <a href="https://doi.org/10.2139/ssrn.2412159">versi kerja</a>).</p>
<p><b>Belum ditampilkan, sengaja:</b> selisih terhadap sasaran inflasi (menunggu sasaran, rentang, dan indeks acuan terverifikasi);
suku bunga riil ex ante (perlu ekspektasi inflasi berhorizon sesuai); rata-rata kejutan lintas indikator.</p>
<p><b>Warna</b> pada tab ini menunjukkan arah perubahan, bukan penilaian baik/buruk: penurunan inflasi menuju sasaran berbeda dari deflasi.</p>"""

    return ("<h2>Inflasi dan Kebijakan</h2><p class='sub'>Inflation &amp; Policy — apakah tekanan harga mereda, dan bagaimana "
            "arah respons moneter?</p>" + ringkasan(kal)
            + heatmap(k, ["cpi_yoy", "cpi_mtm", "core_yoy", "ppi_yoy", "policy"], "Inflasi dan suku bunga kebijakan", warna_arah=False)
            + "<div class='dua'><div>" + garis_multi(k, ["cpi_yoy", "core_yoy", "cpi_mtm", "ppi_yoy"], "g2", acuan_nol=True)
            + "</div><div>" + garis_multi(k, ["policy"], "g3", langkah=True, judul_awal="Level dan tanggal berlaku — ")
            + "</div></div>" + tabel_kep + kj_html
            + f"<details><summary>Metode dan kualitas data — Inflasi dan Kebijakan</summary>{metode}"
            + panel_kualitas(k, ["cpi_yoy", "cpi_mtm", "core_yoy", "ppi_yoy", "policy"]) + "</details>")


# ====================================================================== TAB 3
def _isi_pasar(k: Konteks, P: pd.DataFrame, sfx: str) -> str:
    NAMA, hz = k.NAMA, HORIZON[sfx]
    obl = P[(P["kelompok"] == "biaya_pendanaan") & P["negara_id"].isin(k.NEG)].copy()
    if k.D["mode"] != "demo":
        obl = obl[obl["nama"].astype(str).str.strip().str.upper().str.endswith(" 10Y")]  # bukan TIPS/indeks
    obl = obl.sort_values("tanggal").groupby("negara_id").tail(1)
    obl["bps"] = T.ke_bps(obl[f"ch_{sfx}"])
    obl["nama_ng"] = obl["negara_id"].map(NAMA)
    obl["level"] = obl["last"].map(lambda v: f"Level {v:.2f}%")

    kode = dict(zip(k.NG["id"], k.NG["kode_mata_uang"]))
    kurs = P[P["kelompok"] == "nilai_tukar"]
    bk = []
    for nid in k.NEG:
        kd = kode[nid]
        if kd == "USD":
            continue
        c = kurs[kurs["simbol"].astype(str).str.upper().str.split(":").str[0].isin([f"USD{kd}", f"{kd}USD"])]
        if c.empty:
            continue
        c = c.iloc[0]
        bk.append({"nama_ng": NAMA[nid], "simbol": c["simbol"],
                   "v": float(T.nilai_domestik_vs_usd(c["simbol"], c[f"pct_{sfx}"]))})
    kt = pd.DataFrame(bk)
    saham = P[(P["kelompok"] == "aset_risiko") & P["negara_id"].isin(k.NEG)].groupby("negara_id").head(1).copy()
    saham["nama_ng"] = saham["negara_id"].map(NAMA)
    vix = P[P["nama"].astype(str).str.upper().str.contains("VIX")]

    kal = []
    if len(obl):
        kal.append(f"Yield 10 tahun naik di <b>{int((obl['bps'] > 0).sum())} dari {len(obl)}</b> pasar ({hz}); median perubahan "
                   f"{obl['bps'].median():+.0f} bps — kenaikan berarti biaya pendanaan pemerintah lebih mahal, tetapi penyebabnya "
                   "(premi risiko, ekspektasi kebijakan, atau prospek pertumbuhan) perlu dibedakan.")
    if len(kt):
        kal.append(f"Mata uang domestik melemah terhadap USD di <b>{int((kt['v'] < 0).sum())} dari {len(kt)}</b> negara ({hz}); "
                   f"median {kt['v'].median():+.1f}%.")
    if len(saham):
        kal.append(f"Indeks saham utama turun di <b>{int((saham[f'pct_{sfx}'] < 0).sum())} dari {len(saham)}</b> pasar ({hz}).")
    if len(vix):
        kal.append(f"VIX {vix.iloc[0]['last']:.1f} ({fmt(vix.iloc[0][f'pct_{sfx}'], 0, True)}% {hz}). VIX, dolar AS, yield AS, "
                   "dan saham AS bukan empat bukti independen.")

    kom = P[P["kelompok"] == "komoditas"].copy()
    peta = {n.lower(): g for g, ns in K.pasar()["komoditas_pilihan"].items() for n in ns}
    kom["grup"] = kom["nama"].astype(str).str.lower().map(peta)
    kom = kom.dropna(subset=["grup"]).drop_duplicates("nama")
    if len(kom):
        kom = kom.sort_values(["grup", f"pct_{sfx}"])
        fig = go.Figure()
        for j, (g, d) in enumerate(kom.groupby("grup", sort=False)):
            fig.add_trace(go.Bar(x=d[f"pct_{sfx}"], y=d["nama"], orientation="h", name=g.capitalize(),
                                 marker=dict(color=SERI[j % 3], line=dict(width=0)),
                                 hovertemplate="%{y}: %{x:+.1f}%<extra></extra>"))
        kom_html = (fig_html(tata_letak(fig, max(340, 70 + 22 * len(kom)), f"Komoditas ({hz}, %)"))
                    + "<p class='kecil'>Warna = kelompok komoditas, bukan penilaian. Kenaikan harga bermakna berbeda bagi "
                      "eksportir, importir, inflasi, dan penerimaan fiskal.</p>")
    else:
        kom_html = info("Komoditas pilihan tidak ditemukan di daftar pasar — sesuaikan nama di config/indikator.yaml.")

    return (ringkasan(kal)
            + "<div class='dua'><div>" + bar_h(obl, "bps", "nama_ng", f"Biaya pendanaan — perubahan yield 10Y ({hz})",
                                               "bps (+ = yield naik)", positif_biru=False, hover_extra="level")
            + "</div><div>" + bar_h(kt, "v", "nama_ng", f"Nilai tukar terhadap USD ({hz})",
                                    "% (+ = mata uang domestik menguat thd USD)", hover_extra="simbol")
            + "</div></div><div class='dua'><div>" + bar_h(saham, f"pct_{sfx}", "nama_ng",
                                                           f"Harga aset risiko — indeks saham ({hz}, %)", "%", hover_extra="nama")
            + f"</div><div>{kom_html}</div></div>")


def tab_keuangan(k: Konteks) -> str:
    P = k.D["pasar"] if isinstance(k.D["pasar"], pd.DataFrame) else pd.DataFrame()
    if P.empty:
        isi = info("Data pasar tidak tersedia pada akses ini.")
    else:
        isi = (pemilih("hz", [("m", "bulanan"), ("w", "mingguan"), ("y", "tahunan")], "Horizon perubahan:")
               + "".join(panel("hz", s, _isi_pasar(k, P, s), s == "m") for s in ["m", "w", "y"]))
    ktx = k.RINGKAS[k.RINGKAS["indikator_id"].isin(["debt_gdp", "ca_gdp"])]
    if ktx.empty:
        ker = info("Utang dan transaksi berjalan tidak tersedia.")
    else:
        pv = ktx.assign(t=[f"{v:.1f} ({label_periode(p, 'A')})" for v, p in zip(ktx["nilai_terakhir"], ktx["periode_terakhir"])])
        pv = pv.pivot(index="negara_id", columns="indikator_id", values="t")
        pv.columns = [k.INFO.loc[c, "nama"] for c in pv.columns]
        pv.index = [k.NAMA[x] for x in pv.index]
        ker = tabel_html(pv.reset_index().rename(columns={"index": "Negara"}))
    metode = """
<p><b>Landasan.</b> Bukti dikelompokkan menjadi biaya pendanaan, harga risiko/likuiditas, nilai tukar dan aset, serta komoditas.
Kondisi keuangan yang mengetat dibedakan dari stres, dan keduanya dari kerentanan jangka panjang. Indeks kondisi keuangan memiliki
tujuan berbeda; komponen statistik bersama tidak otomatis sama dengan dampak pada pertumbuhan
(<a href="https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html">Federal Reserve, FCI-G</a>;
<a href="https://www.bis.org/publications/aer-2025/financial-conditions-changing-global-financial-system">BIS, 2025</a>).</p>
<p><b>Mengapa belum ada skor FCI.</b> Arrigoni, Bobașu &amp; Venditti (2022, <a href="https://doi.org/10.1057/s41308-022-00170-y">DOI</a>)
menunjukkan kombinasi bobot sama kompetitif, tetapi tidak unggul di semua negara/target; skor baseline (rata-rata per kelompok lalu
antar kelompok, pemulusan satu sisi) baru dihitung bila kelompok wajib tersedia dan tanda/bobot diuji. Kurs di luar skor sampai
salurannya dibenarkan.</p>
<p><b>Konvensi.</b> Yield dalam bps (perubahan TE diasumsikan poin persen — verifikasi). Kurs dinormalkan menjadi nilai mata uang
domestik terhadap USD: USDXXX naik = XXX melemah. Perubahan saham = indeks harga, bukan total return. Persentil/deviasi standar
hanyalah posisi relatif, bukan probabilitas krisis.</p>"""
    mentah = ""
    if not P.empty:
        kol = [c for c in ["kelompok", "simbol", "nama", "negara_id", "tanggal", "last", "ch_w", "ch_m", "ch_y",
                           "pct_w", "pct_m", "pct_y", "diambil_utc"] if c in P]
        mentah = f"<h4>Data pasar mentah</h4><div class='gulir'>{tabel_html(P[kol])}</div>"
    return ("<h2>Kondisi Keuangan dan Risiko</h2><p class='sub'>Financial Conditions &amp; Risks — apakah pembiayaan melonggar "
            "atau mengetat, dan dari mana tekanan global muncul?</p>" + isi
            + "<h3>Kerentanan (konteks berfrekuensi rendah, bukan bukti stres harian)</h3>" + ker
            + f"<details><summary>Metode dan kualitas data — Kondisi Keuangan dan Risiko</summary>{metode}{mentah}</details>")


# ====================================================================== dokumen
CSS = f"""
*{{box-sizing:border-box}} body{{margin:0;font-family:'Segoe UI',Arial,sans-serif;color:{INK};background:#f4f6fa}}
header{{background:{NAVY};color:#fff;padding:18px 32px 0}} header h1{{margin:0;font-size:26px}}
header .meta{{color:#c9d3e6;font-size:13px;margin:6px 0 12px}}
nav{{display:flex;gap:4px}} nav button{{background:transparent;color:#c9d3e6;border:0;padding:10px 18px;font-size:14px;
 cursor:pointer;border-bottom:4px solid transparent;font-family:inherit}}
nav button.aktif{{color:#fff;border-bottom-color:{KUNING};font-weight:600}}
main{{max-width:1400px;margin:0 auto;padding:18px 32px 40px}} section{{display:none}} section.aktif{{display:block}}
h2{{color:{NAVY};margin:6px 0 2px}} h3{{color:{NAVY};margin:26px 0 6px;font-size:17px}} h4{{color:{NAVY};margin:16px 0 6px}}
.sub{{color:{INK2};margin:0 0 12px;font-size:14px}} .kecil{{color:{INK2};font-size:12.5px;margin:4px 0 14px}}
.ringkasan{{border-left:5px solid {KUNING};background:#fbf8ec;padding:10px 16px;border-radius:4px;margin:8px 0 14px}}
.ringkasan ul{{margin:0;padding-left:18px}} .ringkasan li{{margin:3px 0;line-height:1.5}}
.demo{{background:#fdecea;border:1px solid {MERAH};color:#8a1c1c;padding:9px 14px;border-radius:4px;font-weight:600;margin:0 0 10px}}
.peringatan{{overflow-wrap:anywhere;background:#fff4e5;border:1px solid #f2a600;padding:8px 14px;border-radius:4px;margin:0 0 8px;font-size:13.5px}}
.info{{background:#eef4fd;color:#1b4b8f;padding:9px 14px;border-radius:4px;margin:8px 0;font-size:13.5px}}
.kartu-baris{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:0 0 14px}}
.kartu{{background:#fff;border:1px solid #e3e7ef;border-radius:6px;padding:12px 16px}}
.k-label{{color:{INK2};font-size:13px}} .k-nilai{{color:{NAVY};font-size:32px;font-weight:600;margin:2px 0}} .k-sub{{color:{INK2};font-size:12px}}
.dua{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:6px 0}}
.dua>div,.plotly-graph-div{{min-width:0}}
section>div.plotly-graph-div,.dua>div>div,.panel-pilih{{background:#fff}}
.pemilih{{font-size:13.5px;color:{INK2};display:inline-block;margin:10px 0 4px}}
.pemilih select{{font-family:inherit;font-size:13.5px;padding:4px 8px;border:1px solid #c7cfdd;border-radius:4px;margin-left:6px}}
table.tbl{{border-collapse:collapse;width:100%;font-size:13px;background:#fff;margin:6px 0 10px}}
table.tbl th{{background:#eef1f7;color:{NAVY};text-align:left;padding:7px 9px;border-bottom:1px solid #d5dbe6;position:sticky;top:0}}
table.tbl td{{padding:6px 9px;border-bottom:1px solid #eceff4}} table.tbl tr:hover td{{background:#f7f9fc}}
.gulir{{max-height:420px;overflow:auto;border:1px solid #e3e7ef}}
details{{background:#fff;border:1px solid #e3e7ef;border-radius:6px;padding:10px 16px;margin:22px 0 8px}}
.peringatan details.rinci{{border:0;padding:0;margin:4px 0 0;background:transparent}}
details summary{{cursor:pointer;font-weight:600;color:{NAVY}}} details p{{line-height:1.55;font-size:14px}}
footer{{color:{INK2};font-size:12px;max-width:1400px;margin:0 auto;padding:0 32px 30px}}
a{{color:#1757ac}}
@media print{{nav,.pemilih{{display:none}} section{{display:block!important;page-break-after:always}}}}
"""

JS = """
function tab(i){document.querySelectorAll('nav button').forEach((b,j)=>b.classList.toggle('aktif',i===j));
 document.querySelectorAll('main section').forEach((s,j)=>s.classList.toggle('aktif',i===j));ukur();}
function pilih(g,v){document.querySelectorAll(`.panel-pilih[data-grup="${g}"]`).forEach(d=>{
 d.style.display=(d.dataset.nilai===v)?'block':'none';});ukur();}
function ukur(){setTimeout(()=>document.querySelectorAll('.plotly-graph-div').forEach(d=>{
 if(d.offsetParent!==null){try{Plotly.Plots.resize(d)}catch(e){}}}),30);}
window.addEventListener('load',ukur);
"""


def bangun(D: dict, kelompok=None, cohort=True, tahun_mulai=0, plotly_cdn=False) -> str:
    _ID_FIG[0] = 0
    k = Konteks(D, kelompok, cohort, tahun_mulai)
    peringatan = ""
    if D["mode"] == "demo":
        peringatan += ("<div class='demo'>MODE DEMO — seluruh angka adalah data sintetis untuk menguji tampilan dan metode, "
                       "bukan kondisi ekonomi sebenarnya. Jangan dikutip.</div>")
    masalah = [s for s in D["status"] if s["status"] in ("gagal", "kosong", "terbatas")]
    if masalah:
        grup = {}
        for s in masalah:
            grup.setdefault(s["komponen"].split(":")[0], []).append(s["pesan"])
        ringkas = "; ".join(f"{k_} ({len(v)})" if len(v) > 1 else k_ for k_, v in grup.items())
        rinci = "".join(f"<li><b>{e(s['komponen'])}</b> — {e(s['pesan'][:300])}</li>" for s in masalah)
        peringatan += (f"<div class='peringatan'><b>Sebagian data tidak termuat:</b> {e(ringkas)}."
                       f"<details class='rinci'><summary>Rincian</summary><ul>{rinci}</ul></details></div>")
    if k.obs.empty:
        peringatan += info("Tidak ada observasi untuk cakupan ini. Periksa kunci API atau jalankan scripts/audit_katalog.py.")

    isi_tab = [tab_siklus(k), tab_inflasi(k), tab_keuangan(k)]
    status = pd.DataFrame(D["status"]) if D["status"] else pd.DataFrame([{"komponen": "semua", "status": "ok", "pesan": ""}])
    plotly = ('<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>' if plotly_cdn
              else f"<script>{get_plotlyjs()}</script>")
    sekarang = datetime.now()
    segar = ""
    if D.get("cache"):
        c = D["cache"]
        segar = (f" · data: {c['n_baru']} tarikan baru, {c['n_cache']} dari cache"
                 + (f" (tertua {e(c['cache_tertua'][:16].replace('T', ' '))} UTC)" if c.get("cache_tertua") else ""))
    cakupan = ", ".join(kelompok) if kelompok else "semua kelompok"
    return f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dashboard Makro Global — {sekarang:%d %b %Y}</title>{plotly}<style>{CSS}</style></head>
<body>
<header><h1>Dashboard Makro Global</h1>
<div class="meta">Sumber: <b>{e(D['label'])}</b> · {len(k.NEG)} negara/agregat ({e(cakupan)}{', cohort tetap' if cohort else ''}) ·
setiap angka membawa periode referensinya sendiri · dibangkitkan {sekarang:%d %b %Y %H:%M} ·
metode {e(k.PAR['versi_metode'])} (parameter {e(k.PAR['status'])}){segar}</div>
<nav><button class="aktif" onclick="tab(0)">1 · Siklus Ekonomi</button><button onclick="tab(1)">2 · Inflasi dan Kebijakan</button>
<button onclick="tab(2)">3 · Kondisi Keuangan dan Risiko</button></nav></header>
<main>{peringatan}
<section class="aktif">{isi_tab[0]}</section><section>{isi_tab[1]}</section><section>{isi_tab[2]}</section>
<details><summary>Status pemuatan data</summary>{tabel_html(status)}</details>
</main>
<footer>Data aktual, konsensus, TEForecast, hasil olahan, dan penilaian analis dipisahkan. Trading Economics adalah saluran data;
sumber resmi asal tercatat di panel metadata. Hak distribusi data mengikuti lisensi langganan TE.</footer>
<script>{JS}</script></body></html>"""
