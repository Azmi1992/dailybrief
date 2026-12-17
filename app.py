"""Dashboard Makro Global — tiga tab (Siklus Ekonomi · Inflasi dan Kebijakan · Kondisi Keuangan dan Risiko).

Jalankan:  streamlit run app.py
Metodologi: docs/Rancangan_Metodologi_Dashboard_Global_3_Tab.md
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import konfigurasi as K
from src import transformasi as T
from src.kualitas import LABEL_FREK, label_periode, matriks_ketersediaan, ringkas_seri
from src.sumber import muat_demo, muat_te

# ------------------------------------------------------------------ gaya
NAVY, KUNING = "#0B2A5B", "#F2B705"
SERI = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
DIVERGEN = [[0, "#ec4647"], [0.5, "#efefef"], [1, "#257de0"]]
INK, INK2, GRID = "#191919", "#666666", "#e7e7e7"
CFG = {"displayModeBar": False}
_V = tuple(int(x) for x in st.__version__.split(".")[:2])
LEBAR = {"width": "stretch"} if _V >= (1, 48) else {"use_container_width": True}

st.set_page_config(page_title="Dashboard Makro Global", layout="wide", page_icon="🌐")
st.markdown(f"""
<style>
  .block-container {{padding-top: 1.4rem;}}
  h1, h2, h3 {{color: {NAVY};}}
  .ringkasan {{border-left: 5px solid {KUNING}; background:#fbf8ec; padding: .8rem 1rem; border-radius: 4px;
              color:{INK}; font-size: 0.98rem; line-height:1.5}}
  .demo {{background:#fdecea; border:1px solid #ec4647; color:#8a1c1c; padding:.5rem .9rem; border-radius:4px;
          font-weight:600}}
  .kecil {{color:{INK2}; font-size:.82rem}}
  div[data-testid="stMetricValue"] {{color:{NAVY};}}
</style>""", unsafe_allow_html=True)


def tata_letak(fig: go.Figure, tinggi: int = 360, judul: str | None = None) -> go.Figure:
    fig.update_layout(height=tinggi, margin=dict(l=10, r=10, t=40 if judul else 12, b=10),
                      paper_bgcolor="white", plot_bgcolor="white", font=dict(color=INK, size=12),
                      title=dict(text=judul, font=dict(size=14, color=NAVY)) if judul else None,
                      legend=dict(orientation="h", y=-0.18, font=dict(color=INK2)),
                      hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(gridcolor=GRID, linecolor="#c2c2c2", tickfont=dict(color=INK2))
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#c2c2c2", tickfont=dict(color=INK2))
    return fig


def fmt(x, d=1, tanda=False):
    if x is None or (isinstance(x, float) and np.isnan(x)) or pd.isna(x):
        return "n.a."
    return f"{x:+.{d}f}" if tanda else f"{x:.{d}f}"


# ------------------------------------------------------------------ sidebar
NG, IND, PAR = K.negara(), K.indikator(), K.parameter()
NAMA_NG = dict(zip(NG["id"], NG["nama"]))
INFO = IND.set_index("id")

with st.sidebar:
    st.markdown(f"### 🌐 Dashboard Makro Global")
    def _kunci_tersimpan():
        try:
            k = st.secrets.get("TE_API_KEY", None)
        except Exception:
            k = None
        return k or os.environ.get("TE_API_KEY")

    mode = st.radio("Sumber data", ["Trading Economics (API)", "Demo sintetis"],
                    index=0 if _kunci_tersimpan() else 1,
                    help="Demo sintetis hanya untuk menguji tampilan dan alur metode.")
    kunci = None
    if mode.startswith("Trading"):
        kunci = _kunci_tersimpan()
        masuk = st.text_input("Kunci API TE (opsional)", type="password",
                              help="Tidak disimpan. Lebih aman: set variabel lingkungan TE_API_KEY "
                                   "atau isi .streamlit/secrets.toml.")
        kunci = masuk or kunci
        if not kunci:
            st.caption("Tanpa kunci: memakai akses tamu TE (cakupan sangat terbatas).")
    semua_kel = sorted({k for ks in NG["kelompok"] for k in ks})
    kel = st.multiselect("Kelompok negara", semua_kel, default=semua_kel)
    cohort = st.checkbox("Hanya cohort tetap", value=True,
                         help="Cohort stabil agar perubahan komposisi sampel tidak terbaca sebagai perubahan ekonomi.")
    tahun_mulai = st.slider("Grafik mulai tahun", 2015, pd.Timestamp.today().year - 1, 2019)
    perbarui = st.button("🔄 Tarik ulang data")
    st.markdown(f"<div class='kecil'>Versi metode <b>{PAR['versi_metode']}</b> · parameter berstatus "
                f"<i>{PAR['status']}</i> (config/parameter.yaml)</div>", unsafe_allow_html=True)


@st.cache_data(ttl=6 * 3600, show_spinner="Memuat data…")
def ambil(mode: str, kunci: str | None, paksa_token: int):
    if mode.startswith("Demo"):
        return muat_demo()
    return muat_te(kunci, paksa=paksa_token > 0)


if perbarui:
    st.session_state["paksa"] = st.session_state.get("paksa", 0) + 1
    ambil.clear()
D = ambil(mode, kunci, st.session_state.get("paksa", 0))

pilih_ng = NG[NG["kelompok"].apply(lambda k: any(x in kel for x in k))]
if cohort:
    pilih_ng = pilih_ng[pilih_ng["cohort_tetap"]]
NEG = pilih_ng["id"].tolist()


def bawaan(iid: str, n: int = 5) -> list[str]:
    """Negara bawaan grafik: yang punya data, Indonesia didahulukan."""
    ada = set(D["obs"].loc[D["obs"]["indikator_id"] == iid, "negara_id"])
    urut = (["IDN"] if "IDN" in NEG else []) + [x for x in NEG if x != "IDN"]
    return [x for x in urut if x in ada][:n]

obs = T.setarakan_qoq(D["obs"], D["meta"])
obs["periode"] = pd.to_datetime(obs["periode"])
obs = obs[obs["negara_id"].isin(NEG)]
MOM = T.tabel_momentum(obs, IND)
RINGKAS = ringkas_seri(obs)
MOM_AKHIR = MOM.dropna(subset=["momentum"]).sort_values("periode").groupby(["negara_id", "indikator_id"]).tail(1)

# ------------------------------------------------------------------ kepala
st.title("Dashboard Makro Global")
st.markdown(f"<div class='kecil'>Sumber: <b>{D['label']}</b> · {len(NEG)} negara/agregat dalam cakupan · "
            f"setiap angka membawa periode referensinya sendiri · dibuat {pd.Timestamp.today():%d %b %Y}</div>",
            unsafe_allow_html=True)
if D["mode"] == "demo":
    st.markdown("<div class='demo'>MODE DEMO — seluruh angka adalah data sintetis untuk menguji tampilan dan "
                "metode, bukan kondisi ekonomi sebenarnya. Jangan dikutip.</div>", unsafe_allow_html=True)
for s in D["status"]:
    if s["status"] in ("gagal", "kosong"):
        st.warning(f"**{s['komponen']}** — {s['pesan']}")
    elif s["status"] == "terbatas":
        st.info(s["pesan"])

if obs.empty:
    st.error("Tidak ada observasi yang dapat ditampilkan untuk cakupan ini. Periksa status di atas, "
             "kunci API, atau jalankan scripts/audit_katalog.py.")


# ------------------------------------------------------------------ komponen bersama
def heatmap(indikator_ids: list[str], judul: str, warna_arah: bool = True):
    """Negara × indikator. Teks = nilai terakhir + periode; warna = momentum relatif dalam kolom."""
    if MOM_AKHIR.empty:
        st.info("Belum ada momentum yang dapat dihitung.")
        return
    baris = [n for n in NEG]
    z, teks, hover = [], [], []
    for nid in baris:
        rz, rt, rh = [], [], []
        for iid in indikator_ids:
            i = INFO.loc[iid]
            r = RINGKAS[(RINGKAS["negara_id"] == nid) & (RINGKAS["indikator_id"] == iid)]
            m = MOM_AKHIR[(MOM_AKHIR["negara_id"] == nid) & (MOM_AKHIR["indikator_id"] == iid)]
            if r.empty:
                rz.append(np.nan); rt.append("—"); rh.append("Tidak tersedia"); continue
            r = r.iloc[0]
            mv = m["skor_arah" if warna_arah else "momentum"].iloc[0] if not m.empty else np.nan
            rz.append(mv)
            usang = " ⚠" if r["freshness"] == "usang" else ""
            rt.append(f"{fmt(r['nilai_terakhir'])}<br><span style='font-size:9px'>{label_periode(r['periode_terakhir'], r['frekuensi'])}{usang}</span>")
            mm = m["momentum"].iloc[0] if not m.empty else np.nan
            rh.append(f"{i['nama']} · {NAMA_NG[nid]}<br>Nilai: {fmt(r['nilai_terakhir'], 2)} {i['satuan']}"
                      f"<br>Periode: {label_periode(r['periode_terakhir'], r['frekuensi'])} ({r['freshness']})"
                      f"<br>Momentum: {fmt(mm, 2, True)} {T.satuan_momentum(i['konsep'])}")
        z.append(rz); teks.append(rt); hover.append(rh)
    z = np.array(z, dtype=float)
    skala = np.nanmax(np.abs(z), axis=0)
    skala[~np.isfinite(skala) | (skala == 0)] = 1
    zn = z / skala
    fig = go.Figure(go.Heatmap(z=zn, x=[INFO.loc[i, "nama"] for i in indikator_ids], y=[NAMA_NG[n] for n in baris],
                               text=teks, texttemplate="%{text}", customdata=hover, hovertemplate="%{customdata}<extra></extra>",
                               colorscale=DIVERGEN, zmin=-1, zmax=1, xgap=2, ygap=2, showscale=False,
                               textfont=dict(size=11, color=INK)))
    fig.update_layout(plot_bgcolor="#f6f6f6")
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="top", tickangle=0)
    tata_letak(fig, 90 + 30 * len(baris), judul)
    fig.update_layout(margin=dict(t=78), title=dict(y=0.995, yanchor="top"))
    st.plotly_chart(fig, **LEBAR, config=CFG)
    st.caption("Teks sel = nilai terakhir dan periode referensinya (⚠ = usang menurut batas frekuensi). "
               + ("Warna = arah momentum terhadap aktivitas (biru menguat, merah melemah), diskalakan per kolom; "
                  if warna_arah else "Warna = arah perubahan (biru naik, merah turun), diskalakan per kolom — bukan penilaian baik/buruk; ")
               + "abu-abu = tidak tersedia, tidak dihitung sebagai stagnan.")


def grafik_garis(iid: str, negara_ids: list[str], judul: str, acuan=None, langkah=False):
    i = INFO.loc[iid]
    d = obs[(obs["indikator_id"] == iid) & obs["negara_id"].isin(negara_ids) &
            (obs["periode"].dt.year >= tahun_mulai)]
    if d.empty:
        st.info(f"{i['nama']}: tidak ada data untuk negara terpilih.")
        return
    fig = go.Figure()
    for k, nid in enumerate(negara_ids[:8]):
        g = d[d["negara_id"] == nid]
        if g.empty:
            continue
        fig.add_trace(go.Scatter(x=g["periode"], y=g["nilai"], name=NAMA_NG[nid], mode="lines",
                                 line=dict(width=2, color=SERI[k % 8], shape="hv" if langkah else "linear"),
                                 hovertemplate=f"{NAMA_NG[nid]}<br>%{{x|%b %Y}}: %{{y:.2f}} {i['satuan']}<extra></extra>"))
    if acuan is not None:
        fig.add_hline(y=acuan, line=dict(color="#999", dash="dot", width=1))
    fig.update_layout(hovermode="x unified")
    fig.update_yaxes(title=dict(text=i["satuan"], font=dict(color=INK2)))
    st.plotly_chart(tata_letak(fig, 340, judul), **LEBAR, config=CFG)


def panel_kualitas(indikator_ids: list[str]):
    m = matriks_ketersediaan(obs, D["meta"])
    m = m[m["indikator_id"].isin(indikator_ids) & m["negara_id"].isin(NEG)]
    tab = m.pivot(index="negara_id", columns="indikator_id", values="freshness").rename(index=NAMA_NG)
    tab.columns = [INFO.loc[c, "nama"] for c in tab.columns]
    st.markdown("**Kelengkapan dan freshness** (batas per frekuensi: " +
                ", ".join(f"{LABEL_FREK[k]} {v} hari" for k, v in PAR["freshness"].items()) + ")")
    st.dataframe(tab, **LEBAR)
    kol = [c for c in ["negara_id", "indikator_id", "sumber_asal", "url_sumber", "satuan_te", "frekuensi_te",
                       "penyesuaian", "simbol", "periode_terakhir", "last_update", "diambil_utc"] if c in m]
    with st.popover("Metadata seri (sumber asal, simbol, waktu)"):
        st.dataframe(m[kol].assign(negara_id=m["negara_id"].map(NAMA_NG)), **LEBAR, hide_index=True)


def ringkasan_kotak(kalimat: list[str]):
    st.markdown("<div class='ringkasan'>" + "<br>".join(f"• {k}" for k in kalimat) + "</div>",
                unsafe_allow_html=True)


# ================================================================== TAB
t1, t2, t3 = st.tabs(["1 · Siklus Ekonomi", "2 · Inflasi dan Kebijakan", "3 · Kondisi Keuangan dan Risiko"])

# ------------------------------------------------------------------ TAB 1
with t1:
    st.subheader("Siklus Ekonomi")
    st.markdown("<span class='kecil'>Growth & Business Cycle — ekonomi mana yang menguat atau melemah, "
                "dan seberapa luas perubahannya?</span>", unsafe_allow_html=True)
    ambang_pub = PAR["breadth"]["cakupan_minimum_persen"]
    br = {}
    for iid in ["ip_yoy", "rs_yoy", "pmi_mfg"]:
        snap = T.snapshot_terbaru(MOM, iid, NEG)
        br[iid] = T.ringkas_breadth_snapshot(snap, len(NEG))
    rmn = T.ringkasan_momentum_negara(MOM_AKHIR, IND)

    kal = []
    for iid, b in br.items():
        nama = INFO.loc[iid, "nama"]
        if b["n_layak"] == 0:
            kal.append(f"{nama}: belum ada momentum yang memenuhi syarat.")
        elif b["cakupan_persen"] < ambang_pub:
            kal.append(f"{nama}: cakupan {b['n_layak']}/{b['n_cohort']} negara di bawah ambang publikasi "
                       f"{ambang_pub}% — ringkasan breadth tidak ditampilkan.")
        else:
            kal.append(f"{nama}: momentum membaik di <b>{b['n_positif']} dari {b['n_layak']}</b> negara "
                       f"({b['breadth']:.0f}%), data {label_periode(b['periode_min'], 'M')}–{label_periode(b['periode_maks'], 'M')}.")
    pmi = RINGKAS[(RINGKAS["indikator_id"] == "pmi_mfg")]
    if not pmi.empty:
        kal.append(f"PMI manufaktur di atas 50 (persepsi ekspansi) di <b>{int((pmi['nilai_terakhir'] > 50).sum())} dari "
                   f"{len(pmi)}</b> negara pada rilis terakhir masing-masing.")
    r_ok = rmn.dropna(subset=["ringkasan"])
    if len(r_ok):
        atas = r_ok[r_ok["ringkasan"] > 0].nlargest(3, "ringkasan")["negara_id"].map(NAMA_NG).tolist()
        bawah = r_ok[r_ok["ringkasan"] < 0].nsmallest(3, "ringkasan")["negara_id"].map(NAMA_NG).tolist()
        kal.append(f"Momentum paling konsisten menguat: {', '.join(atas) or 'tidak ada'}; melemah: "
                   f"{', '.join(bawah) or 'tidak ada'} (ringkasan baseline bobot sama per kelompok, bukan proyeksi; "
                   f"{len(r_ok)} negara dengan ≥ 2 kelompok data).")
    ringkasan_kotak(kal)

    c = st.columns(3)
    for kolom, (iid, b) in zip(c, br.items()):
        kolom.metric(f"Breadth momentum · {INFO.loc[iid, 'nama']}",
                     "n.a." if b["n_layak"] == 0 or b["cakupan_persen"] < ambang_pub else f"{b['breadth']:.0f}%",
                     help="Latest-available snapshot: periode antarnegara dapat berbeda.")
        kolom.caption(f"{b['n_positif']}/{b['n_layak']} negara layak · cohort {b['n_cohort']} · "
                      f"{label_periode(b['periode_min'], 'M')}–{label_periode(b['periode_maks'], 'M')}")

    heatmap(["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "pmi_svc", "unemp"],
            "Peta momentum lintas negara")

    a, b_ = st.columns([1.1, 1])
    with a:
        iid_b = st.selectbox("Breadth periode sama untuk", ["ip_yoy", "rs_yoy", "pmi_mfg", "pmi_svc", "unemp"],
                             format_func=lambda x: INFO.loc[x, "nama"], key="b1")
        bt = T.breadth_periode_sama(MOM, iid_b, NEG)
        if not bt.empty:
            bt = bt[pd.to_datetime(bt["periode"]).dt.year >= tahun_mulai]
        if bt.empty:
            st.info("Tidak ada data breadth.")
        else:
            layak = bt["cakupan_persen"] >= ambang_pub
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=bt["periode"], y=bt["breadth"].where(layak), mode="lines", name="Breadth",
                                     line=dict(color=SERI[0], width=2),
                                     customdata=np.c_[bt["n_positif"], bt["n_layak"], bt["n_cohort"]],
                                     hovertemplate="%{x|%b %Y}: %{y:.0f}%<br>%{customdata[0]}/%{customdata[1]} layak · "
                                                   "cohort %{customdata[2]}<extra></extra>"))
            fig.add_hline(y=50, line=dict(color="#999", dash="dot", width=1))
            fig.update_yaxes(range=[0, 100], title=dict(text="% negara dengan momentum membaik", font=dict(color=INK2)))
            st.plotly_chart(tata_letak(fig, 320, f"Breadth momentum — {INFO.loc[iid_b, 'nama']}"),
                            **LEBAR, config=CFG)
            st.caption(f"Garis terputus bila cakupan < {ambang_pub}% cohort. Breadth berbobot sama menjelaskan sebaran "
                       "antarnegara, bukan laju PDB dunia.")
    with b_:
        if rmn.empty:
            st.info("Ringkasan momentum belum dapat dihitung.")
        else:
            r = rmn.dropna(subset=["ringkasan"]).sort_values("ringkasan")
            fig = go.Figure(go.Bar(x=r["ringkasan"], y=r["negara_id"].map(NAMA_NG), orientation="h",
                                   marker=dict(color=np.where(r["ringkasan"] >= 0, SERI[0], "#ec4647"),
                                               line=dict(width=0)),
                                   customdata=np.c_[r["n_kelompok"], r["kelompok"]],
                                   hovertemplate="%{y}: %{x:.2f}<br>%{customdata[0]} kelompok: %{customdata[1]}<extra></extra>"))
            fig.update_xaxes(range=[-1.05, 1.05], title=dict(text="−1 semua melemah · +1 semua menguat", font=dict(color=INK2)))
            st.plotly_chart(tata_letak(fig, max(320, 60 + 22 * len(r)), "Ringkasan momentum per negara (baseline)"), **LEBAR, config=CFG)
            tanpa = rmn[rmn["ringkasan"].isna()]["negara_id"].map(NAMA_NG).tolist()
            if tanpa:
                st.caption("Tidak dihitung (< 2 kelompok data): " + ", ".join(tanpa))

    iid_g = st.selectbox("Seri untuk dibandingkan", ["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "pmi_svc", "unemp", "exp_yoy"],
                         format_func=lambda x: INFO.loc[x, "nama"], key="g1")
    ng_g = st.multiselect("Negara (maks. 8)", NEG, default=bawaan("gdp_yoy"), format_func=NAMA_NG.get, key="n1", max_selections=8)
    grafik_garis(iid_g, ng_g, f"{INFO.loc[iid_g, 'nama']} — periode referensi", acuan=INFO.loc[iid_g, "acuan"]
                 if pd.notna(INFO.loc[iid_g, "acuan"]) else None)
    if iid_g == "gdp_qoq" and obs.loc[obs["indikator_id"] == "gdp_qoq", "dikonversi"].any():
        dk = obs.loc[(obs["indikator_id"] == "gdp_qoq") & obs["dikonversi"], "negara_id"].unique()
        st.caption("Dikonversi dari qoq annualised (SAAR) ke qoq biasa: " + ", ".join(NAMA_NG[x] for x in dk))
    st.caption(INFO.loc[iid_g, "catatan"])

    with st.expander("Metode dan kualitas data — Siklus Ekonomi"):
        st.markdown(r"""
**Landasan.** Pembacaan siklus memisahkan *posisi* (di atas/bawah acuan) dari *arah* (momentum). Kerangka ini mengikuti
tradisi indeks difusi dan *growth cycle* — OECD membedakan perlambatan siklus pertumbuhan dari resesi dalam arti penurunan
level aktivitas ([OECD CLI](https://www.oecd.org/en/data/datasets/oecd-composite-leading-indicators-clis.html)). Indeks difusi
lintas seri dipakai untuk membaca keluasan perubahan (Stekler & Zhao, 2020, [DOI](https://doi.org/10.1007/s41549-020-00046-y));
basis data indikator global lintas negara dibahas Grossman, Mack & Martínez-García (2014, [DOI](https://doi.org/10.3233/JEM-140391)).

**Momentum.** Level indeks riil SA: $m_t = 100\times[\bar x_{t..t-2}/\bar x_{t-3..t-5}-1]$. Seri laju/tingkat/difusi:
selisih rata-rata tiga bulan (pp/poin). Triwulanan: perubahan terhadap triwulan sebelumnya. Tidak dihitung melintasi celah data.

**Breadth.** $B_t = 100 \times$ #negara momentum positif / #negara memenuhi syarat. Dua produk: *periode sama* (grafik) dan
*snapshot terbaru* (kartu; periode antarnegara dapat berbeda, rentang ditampilkan). PMI tidak menggantikan produksi yang belum rilis.

**Ringkasan momentum** = rata-rata tanda momentum dalam kelompok (produksi/permintaan/survei/tenaga kerja), lalu antar
kelompok dengan bobot sama — baseline transparan untuk diuji, bukan leading indicator, output gap, atau probabilitas resesi.
Seri `masuk_skor: false` (PDB, ekspor nominal) tampil sebagai informasi.

**Parameter kandidat** (belum dikalibrasi): jendela 3 bulan, ambang netral 0, ambang publikasi cakupan {ap}%.
""".replace("{ap}", str(ambang_pub)))
        panel_kualitas(["gdp_qoq", "gdp_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "pmi_svc", "unemp", "exp_yoy"])

# ------------------------------------------------------------------ TAB 2
with t2:
    st.subheader("Inflasi dan Kebijakan")
    st.markdown("<span class='kecil'>Inflation & Policy — apakah tekanan harga mereda, dan bagaimana arah respons moneter?</span>",
                unsafe_allow_html=True)
    cpi_m = MOM_AKHIR[MOM_AKHIR["indikator_id"] == "cpi_yoy"]
    core_m = MOM_AKHIR[MOM_AKHIR["indikator_id"] == "core_yoy"]

    # perubahan suku bunga kebijakan terakhir
    pol = obs[obs["indikator_id"] == "policy"].sort_values("periode")
    keputusan = []
    for nid, g in pol.groupby("negara_id"):
        g = g.assign(d=g["nilai"].diff())
        ubah = g[g["d"].fillna(0) != 0]
        last = g.iloc[-1]
        if ubah.empty:
            keputusan.append({"negara_id": nid, "suku_bunga": last["nilai"], "perubahan_terakhir": 0.0,
                              "tanggal_perubahan": pd.NaT, "periode": last["periode"]})
        else:
            u = ubah.iloc[-1]
            keputusan.append({"negara_id": nid, "suku_bunga": last["nilai"], "perubahan_terakhir": u["d"],
                              "tanggal_perubahan": u["periode"], "periode": last["periode"]})
    kep = pd.DataFrame(keputusan)
    enam_bln = pd.Timestamp.today() - pd.DateOffset(months=6)

    kal = []
    if len(cpi_m):
        turun = int((cpi_m["momentum"] < 0).sum())
        kal.append(f"Inflasi umum (yoy) menurun dibanding rata-rata tiga bulan sebelumnya di <b>{turun} dari {len(cpi_m)}</b> negara "
                   "— disinflasi melebar bila proporsi ini naik; perlu dibaca bersama momentum mtm SA karena base effects.")
    if len(core_m):
        kal.append(f"Inflasi inti menurun di <b>{int((core_m['momentum'] < 0).sum())} dari {len(core_m)}</b> negara "
                   "(definisi inti berbeda antarnegara).")
    if len(kep):
        baru = kep[kep["tanggal_perubahan"] >= enam_bln]
        kal.append(f"Dalam enam bulan terakhir: <b>{int((baru['perubahan_terakhir'] < 0).sum())}</b> bank sentral memangkas, "
                   f"<b>{int((baru['perubahan_terakhir'] > 0).sum())}</b> menaikkan, sisanya menahan suku bunga kebijakan "
                   f"(dari {len(kep)} dengan data).")
    ringkasan_kotak(kal or ["Belum ada data inflasi/kebijakan untuk cakupan ini."])

    heatmap(["cpi_yoy", "cpi_mtm", "core_yoy", "ppi_yoy", "policy"], "Inflasi dan suku bunga kebijakan", warna_arah=False)

    a, b_ = st.columns(2)
    with a:
        ng_i = st.multiselect("Negara", NEG, default=bawaan("cpi_yoy"), format_func=NAMA_NG.get, key="n2", max_selections=8)
        iid_i = st.radio("Ukuran", ["cpi_yoy", "core_yoy", "cpi_mtm", "ppi_yoy"], horizontal=True,
                         format_func=lambda x: INFO.loc[x, "nama"], key="r2")
        grafik_garis(iid_i, ng_i, INFO.loc[iid_i, "nama"], acuan=0)
    with b_:
        st.write("")
        grafik_garis("policy", ng_i, "Suku bunga kebijakan (level, tanggal berlaku)", langkah=True)

    if len(kep):
        cp = RINGKAS[RINGKAS["indikator_id"] == "cpi_yoy"].set_index("negara_id")
        kep["inflasi_yoy"] = kep["negara_id"].map(cp["nilai_terakhir"])
        kep["periode_inflasi"] = kep["negara_id"].map(cp["periode_terakhir"])
        kep["bunga_riil_ex_post"] = kep["suku_bunga"] - kep["inflasi_yoy"]
        tampil = pd.DataFrame({
            "Negara": kep["negara_id"].map(NAMA_NG),
            "Suku bunga (%)": kep["suku_bunga"].round(2),
            "Perubahan terakhir (bps)": (kep["perubahan_terakhir"] * 100).round(0),
            "Berlaku": kep["tanggal_perubahan"].dt.strftime("%b %Y").fillna("tidak berubah dlm sampel"),
            "Inflasi yoy (%)": kep["inflasi_yoy"].round(2),
            "Periode inflasi": [label_periode(p, "M") for p in kep["periode_inflasi"]],
            "Bunga riil ex post (pp)": kep["bunga_riil_ex_post"].round(2)})
        st.markdown("**Respons kebijakan** — bunga riil *ex post* = suku bunga kebijakan − inflasi yoy terkini; "
                    "pendekatan kasar, bukan *real policy stance* atau selisih terhadap r-star.")
        st.dataframe(tampil, **LEBAR, hide_index=True)

    st.markdown("**Kejutan rilis terhadap konsensus**")
    kj = T.kejutan(D["kalender"])
    if kj.empty:
        st.info("Kalender rilis tidak tersedia pada akses ini.")
    else:
        kj = kj[kj["negara_id"].isin(NEG) & kj["indikator_id"].isin(["cpi_yoy", "core_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "unemp", "gdp_qoq"])]
        kj = kj[kj["tanggal_rilis_utc"] <= pd.Timestamp.now(tz="UTC").tz_localize(None)]
        ada = [x for x in ["cpi_yoy", "core_yoy", "ip_yoy", "rs_yoy", "pmi_mfg", "unemp", "gdp_qoq"] if x in set(kj["indikator_id"])]
        pilih_kj = st.selectbox("Indikator rilis", ada, format_func=lambda x: INFO.loc[x, "nama"], key="kj") if ada else None
        kj = kj[kj["indikator_id"] == pilih_kj]
        akhir = kj.sort_values("tanggal_rilis_utc").groupby(["negara_id", "indikator_id"]).tail(1)
        st.dataframe(pd.DataFrame({
            "Negara": akhir["negara_id"].map(NAMA_NG), "Indikator": akhir["indikator_id"].map(INFO["nama"]),
            "Rilis": akhir["tanggal_rilis_utc"].dt.strftime("%d %b %Y"), "Referensi": akhir["referensi"],
            "Aktual": akhir["aktual"], "Konsensus": akhir["konsensus"],
            "Kejutan": akhir["kejutan"].round(2), "Kejutan terstandar": akhir["kejutan_std"].round(2),
            "TEForecast (terpisah)": akhir["teforecast"]}).sort_values(["Indikator", "Negara"]).astype(object)
            .where(lambda x: x.notna(), "n.a."),
            **LEBAR, hide_index=True)
        st.caption("Kejutan inflasi positif = di atas ekspektasi, bukan kabar baik. Konsensus kosong → n.a., tidak diganti "
                   "TEForecast. Kejutan terstandar memerlukan ≥ "
                   f"{PAR['kejutan']['minimum_rilis_historis']} rilis terdahulu. Nilai aktual kalender dapat sudah direvisi; "
                   "vintage rilis pertama terkumpul dari snapshot sejak sistem berjalan.")

    with st.expander("Metode dan kualitas data — Inflasi dan Kebijakan"):
        st.markdown("""
**Landasan.** Inflasi yoy dibaca bersama momentum jangka pendek untuk memisahkan base effects dari tekanan harga baru.
Respons kebijakan dibaca dari level, perubahan keputusan, dan tanggal berlaku; level nominal saja tidak menentukan ketat-
longgarnya stance lintas negara karena instrumen, rezim, dan netral rate berbeda.

**Kejutan.** Surprise = aktual rilis pertama − konsensus yang dibekukan sebelum rilis; standardisasi memakai SD kejutan
rilis terdahulu saja (tanpa look-ahead). Berbeda dari *news* model (aktual − ekspektasi bersyarat model); indeks kejutan
bergulir dapat berubah karena rilis lama keluar dari jendela (Scotti, 2016, [versi kerja](https://doi.org/10.2139/ssrn.2412159)).

**Belum ditampilkan, sengaja:** selisih terhadap sasaran inflasi (menunggu sasaran, rentang, dan indeks acuan terverifikasi);
suku bunga riil ex ante (perlu ekspektasi inflasi berhorizon sesuai); rata-rata kejutan lintas indikator.

**Warna** pada tab ini menunjukkan arah perubahan, bukan penilaian baik/buruk: penurunan inflasi menuju sasaran berbeda dari deflasi.
""")
        panel_kualitas(["cpi_yoy", "cpi_mtm", "core_yoy", "ppi_yoy", "policy"])

# ------------------------------------------------------------------ TAB 3
with t3:
    st.subheader("Kondisi Keuangan dan Risiko")
    st.markdown("<span class='kecil'>Financial Conditions & Risks — apakah pembiayaan melonggar atau mengetat, dan dari mana "
                "tekanan global muncul?</span>", unsafe_allow_html=True)
    P = D["pasar"].copy() if isinstance(D["pasar"], pd.DataFrame) else pd.DataFrame()
    hz = st.radio("Horizon perubahan", ["mingguan", "bulanan", "tahunan"], index=1, horizontal=True)
    sfx = {"mingguan": "w", "bulanan": "m", "tahunan": "y"}[hz]

    if P.empty:
        st.info("Data pasar tidak tersedia pada akses ini.")
    else:
        obl = P[(P["kelompok"] == "biaya_pendanaan") & P["negara_id"].isin(NEG)].copy()
        if D["mode"] != "demo":
            obl = obl[obl["nama"].astype(str).str.contains("10Y", case=False)]
        obl = obl.sort_values("tanggal").groupby("negara_id").tail(1)
        obl["bps"] = T.ke_bps(obl[f"ch_{sfx}"])

        kurs = P[P["kelompok"] == "nilai_tukar"].copy()
        kode = dict(zip(NG["id"], NG["kode_mata_uang"]))
        baris_k = []
        for nid in NEG:
            kd = kode[nid]
            if kd == "USD":
                continue
            c = kurs[kurs["simbol"].astype(str).str.upper().str.split(":").str[0].isin([f"USD{kd}", f"{kd}USD"])]
            if c.empty:
                continue
            c = c.iloc[0]
            baris_k.append({"negara_id": nid, "simbol": c["simbol"],
                            "nilai_vs_usd": float(T.nilai_domestik_vs_usd(c["simbol"], c[f"pct_{sfx}"]))})
        kurs_t = pd.DataFrame(baris_k)
        saham = P[(P["kelompok"] == "aset_risiko") & P["negara_id"].isin(NEG)].groupby("negara_id").head(1)
        vix = P[P["nama"].astype(str).str.upper().str.contains("VIX")]

        kal = []
        if len(obl):
            kal.append(f"Yield 10 tahun naik di <b>{int((obl['bps'] > 0).sum())} dari {len(obl)}</b> pasar ({hz}); median perubahan "
                       f"{obl['bps'].median():+.0f} bps — kenaikan berarti biaya pendanaan pemerintah lebih mahal, tetapi penyebabnya "
                       "(premi risiko, ekspektasi kebijakan, atau prospek pertumbuhan) perlu dibedakan.")
        if len(kurs_t):
            kal.append(f"Mata uang domestik melemah terhadap USD di <b>{int((kurs_t['nilai_vs_usd'] < 0).sum())} dari {len(kurs_t)}</b> "
                       f"negara ({hz}); median {kurs_t['nilai_vs_usd'].median():+.1f}%.")
        if len(saham):
            kal.append(f"Indeks saham utama turun di <b>{int((saham[f'pct_{sfx}'] < 0).sum())} dari {len(saham)}</b> pasar.")
        if len(vix):
            kal.append(f"VIX {vix.iloc[0]['last']:.1f} ({vix.iloc[0][f'pct_{sfx}']:+.0f}% {hz}). VIX, dolar AS, yield AS, dan "
                       "saham AS bukan empat bukti independen.")
        ringkasan_kotak(kal)

        a, b_ = st.columns(2)
        with a:
            if len(obl):
                o = obl.sort_values("bps")
                fig = go.Figure(go.Bar(x=o["bps"], y=o["negara_id"].map(NAMA_NG), orientation="h",
                                       marker=dict(color=np.where(o["bps"] >= 0, "#ec4647", SERI[0]), line=dict(width=0)),
                                       customdata=o["last"], hovertemplate="%{y}: %{x:+.0f} bps<br>Level %{customdata:.2f}%<extra></extra>"))
                fig.update_xaxes(title=dict(text="bps (+ = yield naik)", font=dict(color=INK2)))
                st.plotly_chart(tata_letak(fig, 380, f"Biaya pendanaan — perubahan yield 10Y ({hz})"), **LEBAR, config=CFG)
            else:
                st.info("Yield 10Y tidak tersedia untuk cakupan ini.")
        with b_:
            if len(kurs_t):
                k_ = kurs_t.sort_values("nilai_vs_usd")
                fig = go.Figure(go.Bar(x=k_["nilai_vs_usd"], y=k_["negara_id"].map(NAMA_NG), orientation="h",
                                       marker=dict(color=np.where(k_["nilai_vs_usd"] >= 0, SERI[0], "#ec4647"), line=dict(width=0)),
                                       customdata=k_["simbol"], hovertemplate="%{y}: %{x:+.2f}%<br>%{customdata}<extra></extra>"))
                fig.update_xaxes(title=dict(text="% (+ = mata uang domestik menguat thd USD)", font=dict(color=INK2)))
                st.plotly_chart(tata_letak(fig, 380, f"Nilai tukar terhadap USD ({hz})"), **LEBAR, config=CFG)
            else:
                st.info("Kurs tidak tersedia untuk cakupan ini.")

        a, b_ = st.columns(2)
        with a:
            if len(saham):
                s_ = saham.sort_values(f"pct_{sfx}")
                fig = go.Figure(go.Bar(x=s_[f"pct_{sfx}"], y=s_["negara_id"].map(NAMA_NG), orientation="h",
                                       marker=dict(color=np.where(s_[f"pct_{sfx}"] >= 0, SERI[0], "#ec4647"), line=dict(width=0)),
                                       customdata=s_["nama"], hovertemplate="%{customdata}: %{x:+.1f}%<extra></extra>"))
                st.plotly_chart(tata_letak(fig, 380, f"Harga aset risiko — indeks saham ({hz}, %)"), **LEBAR, config=CFG)
        with b_:
            kom = P[P["kelompok"] == "komoditas"].copy()
            pilihan = K.pasar()["komoditas_pilihan"]
            peta = {n.lower(): g for g, ns in pilihan.items() for n in ns}
            kom["grup"] = kom["nama"].astype(str).str.lower().map(peta)
            kom = kom.dropna(subset=["grup"]).drop_duplicates("nama")
            if len(kom):
                kom = kom.sort_values(["grup", f"pct_{sfx}"])
                fig = go.Figure()
                for k, (g, d) in enumerate(kom.groupby("grup", sort=False)):
                    fig.add_trace(go.Bar(x=d[f"pct_{sfx}"], y=d["nama"], orientation="h", name=g.capitalize(),
                                         marker=dict(color=SERI[[0, 1, 2][k % 3]], line=dict(width=0)),
                                         hovertemplate="%{y}: %{x:+.1f}%<extra></extra>"))
                st.plotly_chart(tata_letak(fig, 380, f"Komoditas ({hz}, %)"), **LEBAR, config=CFG)
                st.caption("Warna = kelompok komoditas, bukan penilaian. Kenaikan harga bermakna berbeda bagi eksportir, "
                           "importir, inflasi, dan penerimaan fiskal.")
            else:
                st.info("Komoditas pilihan tidak ditemukan di daftar pasar — sesuaikan nama di config/indikator.yaml.")

    st.markdown("**Kerentanan (konteks berfrekuensi rendah, bukan bukti stres harian)**")
    ktx = RINGKAS[RINGKAS["indikator_id"].isin(["debt_gdp", "ca_gdp"])]
    if ktx.empty:
        st.info("Utang dan transaksi berjalan tidak tersedia.")
    else:
        pv = ktx.assign(teks=[f"{v:.1f} ({label_periode(p, 'A')})" for v, p in zip(ktx["nilai_terakhir"], ktx["periode_terakhir"])])
        pv = pv.pivot(index="negara_id", columns="indikator_id", values="teks").rename(index=NAMA_NG)
        pv.columns = [INFO.loc[c, "nama"] for c in pv.columns]
        pv.index.name = "Negara"
        pv = pv.fillna("n.a.")
        st.dataframe(pv, **LEBAR)

    with st.expander("Metode dan kualitas data — Kondisi Keuangan dan Risiko"):
        st.markdown("""
**Landasan.** Bukti dikelompokkan menjadi biaya pendanaan, harga risiko/likuiditas, nilai tukar dan aset, serta komoditas.
Kondisi keuangan yang mengetat dibedakan dari stres, dan keduanya dari kerentanan jangka panjang. Indeks kondisi keuangan
memiliki tujuan berbeda; komponen statistik bersama tidak otomatis sama dengan dampak pada pertumbuhan
([Federal Reserve, FCI-G](https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html);
[BIS, 2025](https://www.bis.org/publications/aer-2025/financial-conditions-changing-global-financial-system)).

**Mengapa belum ada skor FCI.** Arrigoni, Bobașu & Venditti (2022, [DOI](https://doi.org/10.1057/s41308-022-00170-y)) menunjukkan
kombinasi bobot sama kompetitif, tetapi tidak unggul di semua negara/target; skor baseline (rata-rata per kelompok lalu antar
kelompok, pemulusan satu sisi) baru dihitung bila kelompok wajib tersedia dan tanda/bobot diuji. Kurs di luar skor sampai
salurannya dibenarkan.

**Konvensi.** Yield dalam bps (perubahan TE diasumsikan poin persen — verifikasi). Kurs dinormalkan menjadi nilai mata uang
domestik terhadap USD: USDXXX naik = XXX melemah. Perubahan saham = indeks harga, bukan total return. Persentil/deviasi standar
hanyalah posisi relatif, bukan probabilitas krisis.
""")
        if not P.empty:
            st.dataframe(P, **LEBAR, hide_index=True)

# ------------------------------------------------------------------ kaki
with st.expander("Status pemuatan data"):
    st.dataframe(pd.DataFrame(D["status"]) if D["status"] else pd.DataFrame([{"status": "ok"}]), hide_index=True,
                 **LEBAR)
st.markdown(f"<div class='kecil'>Data aktual, konsensus, TEForecast, hasil olahan, dan penilaian analis dipisahkan. "
            f"Trading Economics adalah saluran data; sumber resmi asal tercatat di panel metadata. "
            f"Hak distribusi data mengikuti lisensi langganan TE.</div>", unsafe_allow_html=True)
