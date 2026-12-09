"""
FitClub Pulse — dashboard Streamlit untuk data warehouse klub fitness.

Taruh file ini di root proyek (sejajar folder etl/, config/, logs/), lalu jalankan:

    streamlit run app.py

Sumber data   : dw_db (PostgreSQL) lewat config/.env — sama persis dengan pipeline ETL.
Kalau DB tidak terjangkau, dashboard otomatis pindah ke MODE DEMO (data contoh yang
angkanya cocok dengan log ETL: membership 4,5 jt, day pass 490 rb, merchandise 1,8 jt).
"""
from __future__ import annotations

import math
import os
import re
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ----------------------------------------------------------------------------
# Konfigurasi dasar
# ----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / "config" / ".env"
LOG_PATH = BASE_DIR / "logs" / "etl.log"

st.set_page_config(
    page_title="FitClub Pulse",
    page_icon="💪",
    layout="wide",
    initial_sidebar_state="auto",
)

# Palet warna
VIOLET, TEAL, CORAL, AMBER = "#7C5CFC", "#17C3A3", "#FF7A59", "#FFB547"
INK, MUTED, GRID = "#1F1B3A", "#7B7896", "#EFEDFA"
SOURCE_COLORS = {"Membership": VIOLET, "Day Pass": TEAL, "Merchandise": CORAL}
SOURCES = list(SOURCE_COLORS)
SOURCE_ICONS = {"Membership": "💎", "Day Pass": "🎟️", "Merchandise": "👕"}

BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
WALKIN = "Walk-in (tanpa member)"

# ----------------------------------------------------------------------------
# Styling (CSS)
# ----------------------------------------------------------------------------
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

.stApp, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp p, .stApp label,
.stApp li, .stApp button, .stApp input, .stApp textarea,
[data-testid="stMarkdownContainer"], [data-baseweb="tab"] {
    font-family: 'Plus Jakarta Sans', system-ui, sans-serif;
}
.stApp {
    background:
        radial-gradient(1100px 480px at 95% -8%, #E8E0FF 0%, transparent 60%),
        radial-gradient(900px 420px at -8% 6%, #FFE5DB 0%, transparent 55%),
        #F7F6FD;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1280px; }

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
    background: #FFFFFF;
    border-right: 1px solid rgba(124, 92, 252, .10);
}
.brand { display:flex; align-items:center; gap:12px; margin: 4px 0 18px 0; }
.brand-logo {
    width: 44px; height: 44px; border-radius: 14px; display:grid; place-items:center;
    font-size: 22px; background: linear-gradient(135deg, #7C5CFC, #FF7A59); color:#fff;
    box-shadow: 0 8px 18px rgba(124, 92, 252, .30);
}
.brand-name { font-weight: 800; font-size: 18px; color: #1F1B3A; line-height: 1.1; }
.brand-tag  { font-size: 12px; color: #7B7896; }
.side-label { font-size: 11px; font-weight: 700; letter-spacing: .08em; color: #A19FBA;
              text-transform: uppercase; margin: 18px 0 6px 0; }
.pill {
    display:inline-flex; align-items:center; gap:7px; padding: 7px 12px; border-radius: 999px;
    font-size: 12.5px; font-weight: 600;
}
.pill.live { background:#E3FAF4; color:#0B8F76; }
.pill.demo { background:#FFF1DA; color:#B26A00; }
.dot { width:8px; height:8px; border-radius:50%; background: currentColor; }

/* ---------- Hero ---------- */
.hero {
    display:flex; justify-content:space-between; align-items:flex-end; gap: 18px; flex-wrap: wrap;
    padding: 26px 30px; border-radius: 28px; color:#fff; margin-bottom: 20px;
    background: linear-gradient(120deg, #6A4BF0 0%, #8B6BFF 45%, #FF8E6B 110%);
    box-shadow: 0 18px 40px rgba(124, 92, 252, .28);
    position: relative; overflow: hidden;
}
.hero::before, .hero::after { content:""; position:absolute; border-radius:50%; background: rgba(255,255,255,.12); }
.hero::before { width: 240px; height: 240px; right: -60px; top: -90px; }
.hero::after  { width: 140px; height: 140px; right: 180px; bottom: -80px; }
.hero > * { position: relative; z-index: 1; }
.hero-hi { font-size: 14px; font-weight: 600; opacity: .92; }
.hero-title { font-size: 34px; font-weight: 800; letter-spacing: -.02em; line-height: 1.15; margin: 2px 0 6px 0; }
.hero-sub { font-size: 14px; opacity: .88; max-width: 560px; }
.chip {
    display:inline-block; background: rgba(255,255,255,.20); backdrop-filter: blur(6px);
    padding: 7px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 600; white-space: nowrap;
}
.chips { display:flex; gap: 8px; flex-wrap: wrap; }

/* ---------- KPI ---------- */
.kpi {
    background:#fff; border-radius: 22px; padding: 18px; position: relative; overflow: hidden;
    box-shadow: 0 8px 30px rgba(124, 92, 252, .08); border: 1px solid rgba(124, 92, 252, .07);
    min-height: 138px; container-type: inline-size; min-width: 0;
}
.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(176px, 1fr)); gap: 16px; }
.hl-grid  { display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 16px; }
.kpi::after {
    content:""; position:absolute; right:-34px; top:-34px; width:110px; height:110px; border-radius:50%;
    background: var(--c); opacity:.11;
}
.kpi-top { display:flex; align-items:center; gap:10px; }
.kpi-ico {
    flex: none; width: 38px; height: 38px; border-radius: 12px; display:grid; place-items:center; font-size: 18px;
    background: color-mix(in srgb, var(--c) 15%, white);
}
.kpi-label { font-size: clamp(11.5px, 6.4cqw, 13px); line-height: 1.25; font-weight: 600; color:#7B7896; min-width: 0; }
.kpi-val { white-space: nowrap; font-size: clamp(18px, 14cqw, 28px); font-weight: 800; color:#1F1B3A; letter-spacing:-.02em; margin: 12px 0 2px 0; }
.kpi-sub { font-size: 12.5px; line-height: 1.4; color:#8E8BA8; font-weight: 500; }
.kpi-sub b { color: var(--c); font-weight: 700; }

/* ---------- Highlight ---------- */
.hl {
    background:#fff; border-radius: 18px; padding: 14px 16px; display:flex; gap:12px; align-items:center;
    border: 1px dashed rgba(124, 92, 252, .30);
}
.hl-ico { font-size: 24px; }
.hl-t { font-size: 12px; color:#8E8BA8; font-weight:600; }
.hl-v { font-size: 14.5px; line-height: 1.3; color:#1F1B3A; font-weight:700; }

/* ---------- Card ---------- */
[class*="st-key-card"] {
    background:#fff; border-radius: 24px; padding: 20px 22px 12px 22px;
    box-shadow: 0 8px 30px rgba(124, 92, 252, .08); border: 1px solid rgba(124, 92, 252, .07);
}
.card-title { font-size: 16px; font-weight: 800; color:#1F1B3A; letter-spacing:-.01em; }
.card-sub { font-size: 12.5px; color:#8E8BA8; margin: 2px 0 8px 0; }

/* ---------- Tabs ---------- */
div:has(> [role="tablist"]) { border-bottom: none !important; box-shadow: none !important; }
[role="tablist"] {
    gap: 6px; background:#fff; padding: 6px; border-radius: 18px; width: fit-content;
    box-shadow: 0 6px 20px rgba(124, 92, 252, .07); border: 1px solid rgba(124, 92, 252, .07) !important;
}
[role="tablist"] [role="tab"] {
    height: 42px; padding: 0 18px; border-radius: 13px; font-weight: 700; color:#7B7896; background: transparent;
}
[role="tablist"] [role="tab"] p { color: inherit; font-weight: 700; }
[role="tablist"] [role="tab"][aria-selected="true"] {
    background: linear-gradient(135deg, #7C5CFC, #9A7CFF); color:#fff !important;
    box-shadow: 0 6px 14px rgba(124, 92, 252, .30);
}
.react-aria-SelectionIndicator, [data-baseweb="tab-highlight"], [data-baseweb="tab-border"] { display:none !important; }
[role="tabpanel"] { padding-top: 18px; }

/* ---------- Responsive ---------- */
@media (max-width: 640px) {
    .hero { padding: 20px 20px; }
    .hero-title { font-size: 26px; }
}

/* ---------- Misc ---------- */
[data-testid="stDataFrame"] { border-radius: 14px; overflow: hidden; }
.foot { text-align:center; color:#A19FBA; font-size:12.5px; margin-top: 28px; }
"""
st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


# ----------------------------------------------------------------------------
# Helper format
# ----------------------------------------------------------------------------
def rp(n: float, compact: bool = True) -> str:
    """Format rupiah. compact=True -> 'Rp 6,79 jt'; False -> 'Rp 6.790.000'."""
    n = float(n)
    if compact:
        a = abs(n)
        if a >= 1e9:
            return f"Rp {n / 1e9:.2f} M".replace(".", ",")
        if a >= 1e6:
            return f"Rp {n / 1e6:.2f} jt".replace(".", ",")
        if a >= 1e3:
            return f"Rp {n / 1e3:.0f} rb"
    return "Rp " + f"{n:,.0f}".replace(",", ".")


def tgl(d) -> str:
    d = pd.Timestamp(d)
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def kpi(label: str, value: str, sub: str, icon: str, color: str) -> str:
    return (
        f'<div class="kpi" style="--c:{color}"><div class="kpi-top">'
        f'<span class="kpi-ico">{icon}</span><span class="kpi-label">{label}</span></div>'
        f'<div class="kpi-val">{value}</div><div class="kpi-sub">{sub}</div></div>'
    )


def kpi_grid(items: list[str]) -> None:
    st.markdown('<div class="kpi-grid">' + "".join(items) + "</div>", unsafe_allow_html=True)


def card_head(title: str, sub: str = "") -> None:
    st.markdown(
        f'<div class="card-title">{title}</div><div class="card-sub">{sub}</div>',
        unsafe_allow_html=True,
    )


def bar_marker(color) -> dict:
    """Marker bar dengan sudut membulat (kalau versi plotly mendukung)."""
    try:
        return go.bar.Marker(color=color, cornerradius=8).to_plotly_json()
    except Exception:  # noqa: BLE001
        return dict(color=color)


def style_fig(fig: go.Figure, height: int = 330, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=4, r=4, t=8, b=4),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, system-ui, sans-serif", color=INK, size=12),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None, traceorder="normal"),
        hoverlabel=dict(bgcolor="white", bordercolor="#E7E4F5", font_size=12.5),
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor="#E7E4F5", ticks="")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, ticks="")
    return fig


# ----------------------------------------------------------------------------
# Data: dari dw_db, atau data demo
# ----------------------------------------------------------------------------
SQL_TX = """
SELECT d.full_date, 'Membership' AS sumber, ms.mshp_name AS item,
       m.member_key, m.memb_name, m.memb_zip, f.payment_amount AS jumlah, 1 AS qty
FROM fact_membership_payment f
JOIN dim_date d        ON d.date_key = f.date_key
JOIN dim_member m      ON m.member_key = f.member_key
JOIN dim_membership ms ON ms.membership_key = f.membership_key
UNION ALL
SELECT d.full_date, 'Day Pass', pc.cat_name,
       m.member_key, m.memb_name, m.memb_zip, f.pass_amount, 1
FROM fact_pass_sales f
JOIN dim_date d          ON d.date_key = f.date_key
JOIN dim_member m        ON m.member_key = f.member_key
JOIN dim_pass_category pc ON pc.pass_cat_key = f.pass_cat_key
UNION ALL
SELECT d.full_date, 'Merchandise', mr.mrch_name,
       m.member_key, m.memb_name, m.memb_zip, f.sales_amount, f.quantity
FROM fact_merchandise_sales f
JOIN dim_date d         ON d.date_key = f.date_key
JOIN dim_member m       ON m.member_key = f.member_key
JOIN dim_merchandise mr ON mr.merchandise_key = f.merchandise_key
"""
SQL_MEMBERS = "SELECT member_key, memb_name, memb_zip FROM dim_member WHERE member_key <> -1"
TX_COLS = ["tanggal", "sumber", "item", "member_key", "member", "kode_pos", "jumlah", "qty"]


@st.cache_data(ttl=300, show_spinner=False)
def load_from_db() -> tuple[pd.DataFrame, pd.DataFrame]:
    import psycopg2
    from dotenv import load_dotenv

    load_dotenv(ENV_PATH)
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        dbname=os.getenv("DW_DB"),
        connect_timeout=4,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(SQL_TX)
            tx = pd.DataFrame(cur.fetchall(), columns=TX_COLS)
            cur.execute(SQL_MEMBERS)
            mem = pd.DataFrame(cur.fetchall(), columns=["member_key", "member", "kode_pos"])
    finally:
        conn.close()
    return tx, mem


def build_demo() -> tuple[pd.DataFrame, pd.DataFrame]:
    members = [(1, "Andi Pratama", "60111"), (2, "Siti Rahmawati", "60222"),
               (3, "Budi Santoso", "60111"), (4, "Dewi Lestari", "60285"),
               (5, "Rizky Hidayat", "60222"), (6, "Maya Putri", "60189")]
    mem = pd.DataFrame(members, columns=["member_key", "member", "kode_pos"])
    info = {k: (n, z) for k, n, z in members}
    info[-1] = ("Unknown", "Unknown")

    plans = {1: ("Basic", 250_000), 2: ("Gold", 500_000), 3: ("Platinum", 750_000)}
    pays = [(1, 2, "2024-01-08"), (2, 3, "2024-02-03"), (3, 1, "2024-03-12"), (4, 2, "2024-04-05"),
            (5, 3, "2024-05-20"), (6, 2, "2024-06-14"), (1, 2, "2024-07-09"), (2, 3, "2024-08-02")]
    cats = {1: ("Reguler", 50_000), 2: ("Weekend", 60_000), 3: ("Pelajar", 35_000)}
    passes = [("2024-01-20", 1, -1), ("2024-02-17", 2, 6), ("2024-03-05", 1, 3), ("2024-04-09", 3, -1),
              ("2024-05-14", 1, 4), ("2024-06-25", 1, -1), ("2024-07-30", 3, 5), ("2024-09-08", 2, 1),
              ("2024-10-22", 1, 2), ("2024-12-03", 1, 6)]
    merch = {1: ("Kaos Club", 150_000), 2: ("Botol Minum", 75_000), 3: ("Handuk Mikrofiber", 60_000),
             4: ("Sarung Tangan", 120_000), 5: ("Tas Gym", 250_000)}
    sales = {1: ("2024-02-10", 1), 2: ("2024-03-18", 2), 3: ("2024-04-27", -1), 4: ("2024-06-02", 3),
             5: ("2024-07-21", 4), 6: ("2024-08-15", 5), 7: ("2024-10-05", 6), 8: ("2024-11-23", 1)}
    sold = [(1, 3, 3), (1, 2, 1), (2, 3, 2), (2, 1, 1), (3, 2, 1), (4, 2, 3), (5, 3, 1),
            (5, 2, 1), (6, 1, 1), (6, 3, 1), (7, 1, 2), (7, 3, 1), (8, 1, 1), (8, 4, 1)]

    rows = []
    for mk, pid, dt in pays:
        rows.append((dt, "Membership", plans[pid][0], mk, *info[mk], plans[pid][1], 1))
    for dt, cid, mk in passes:
        rows.append((dt, "Day Pass", cats[cid][0], mk, *info[mk], cats[cid][1], 1))
    for st_id, mid, q in sold:
        dt, mk = sales[st_id]
        rows.append((dt, "Merchandise", merch[mid][0], mk, *info[mk], merch[mid][1] * q, q))
    return pd.DataFrame(rows, columns=TX_COLS), mem


def prepare(tx: pd.DataFrame) -> pd.DataFrame:
    tx = tx.copy()
    tx["tanggal"] = pd.to_datetime(tx["tanggal"])
    tx["jumlah"] = pd.to_numeric(tx["jumlah"]).astype(float)
    tx["qty"] = pd.to_numeric(tx["qty"]).astype(int)
    tx["walkin"] = tx["member_key"].eq(-1)
    tx["member"] = tx["member"].where(~tx["walkin"], WALKIN)
    tx["kode_pos"] = tx["kode_pos"].where(~tx["walkin"], "-")
    tx["hari"] = tx["tanggal"].dt.dayofweek.map(lambda i: HARI[i])
    return tx


# ----------------------------------------------------------------------------
# Sidebar
# ----------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-logo">💪</div><div>'
        '<div class="brand-name">FitClub Pulse</div>'
        '<div class="brand-tag">Dashboard performa klub</div></div></div>',
        unsafe_allow_html=True,
    )
    force_demo = st.toggle("Pakai data demo", value=not ENV_PATH.is_file(), help="Abaikan database, tampilkan data contoh.")

# Muat data (dengan fallback otomatis ke demo)
db_error = None
mode = "demo"
if not force_demo:
    try:
        tx_raw, mem_raw = load_from_db()
        mode = "live"
    except Exception as exc:  # noqa: BLE001
        db_error = f"{type(exc).__name__}: {str(exc).strip().splitlines()[0] if str(exc).strip() else exc}"
if mode == "demo":
    tx_raw, mem_raw = build_demo()

tx_all = prepare(tx_raw)
if tx_all.empty:
    st.warning("Belum ada transaksi di data warehouse. Jalankan pipeline ETL dulu ya 🙂")
    st.stop()

dmin, dmax = tx_all["tanggal"].min().date(), tx_all["tanggal"].max().date()

with st.sidebar:
    st.markdown('<div class="side-label">Filter</div>', unsafe_allow_html=True)
    rentang = st.date_input("Periode", value=(dmin, dmax), min_value=dmin, max_value=dmax, format="DD/MM/YYYY")
    sumber_pilih = st.multiselect("Sumber pendapatan", SOURCES, default=SOURCES)
    sembunyikan_walkin = st.toggle("Sembunyikan walk-in", value=False,
                                   help="Sembunyikan transaksi tanpa member (member 'Unknown').")

    st.markdown('<div class="side-label">Status data</div>', unsafe_allow_html=True)
    if mode == "live":
        st.markdown('<span class="pill live"><span class="dot"></span>Live dari dw_db</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="pill demo"><span class="dot"></span>Mode demo</span>', unsafe_allow_html=True)
        if db_error:
            with st.expander("Kenapa demo?"):
                st.caption("Database belum terjangkau, jadi dashboard memakai data contoh.")
                st.code(db_error, language=None)
    if st.button("🔄 Refresh data", width="stretch"):
        st.cache_data.clear()
        st.rerun()

# Terapkan filter
if isinstance(rentang, (tuple, list)) and len(rentang) == 2:
    d1, d2 = rentang
else:
    d1 = d2 = rentang[0] if isinstance(rentang, (tuple, list)) else rentang
f = tx_all[(tx_all["tanggal"].dt.date >= d1) & (tx_all["tanggal"].dt.date <= d2)]
f = f[f["sumber"].isin(sumber_pilih)]
if sembunyikan_walkin:
    f = f[~f["walkin"]]

# ----------------------------------------------------------------------------
# Hero
# ----------------------------------------------------------------------------
badge = "🟢 Live dari dw_db" if mode == "live" else "🟠 Mode demo"
st.markdown(
    '<div class="hero"><div>'
    '<div class="hero-hi">Halo, Coach! 👋</div>'
    '<div class="hero-title">FitClub Pulse</div>'
    '<div class="hero-sub">Pantau pendapatan membership, day pass, dan merchandise klub kamu — '
    'semuanya dalam satu layar yang santai.</div></div>'
    f'<div class="chips"><span class="chip">📅 {tgl(d1)} – {tgl(d2)}</span><span class="chip">{badge}</span></div></div>',
    unsafe_allow_html=True,
)

if f.empty:
    st.info("Tidak ada data untuk filter yang dipilih. Coba longgarkan periode atau sumber pendapatan 🙂")
    st.stop()

# ----------------------------------------------------------------------------
# KPI
# ----------------------------------------------------------------------------
total = f["jumlah"].sum()
by_src = f.groupby("sumber")["jumlah"].sum()
n_by_src = f.groupby("sumber")["jumlah"].size()
aktif = f.loc[~f["walkin"], "member_key"].nunique()
terdaftar = len(mem_raw)

items = [kpi("Total pendapatan", rp(total), f"{rp(total, False)} · <b>{len(f)}</b> transaksi", "💰", AMBER)]
for src in SOURCES:
    val = by_src.get(src, 0.0)
    share = val / total * 100 if total else 0
    items.append(kpi(src, rp(val), f"<b>{share:.0f}%</b> dari total · {n_by_src.get(src, 0)} transaksi",
                     SOURCE_ICONS[src], SOURCE_COLORS[src]))
items.append(kpi("Member aktif", f"{aktif}", f"dari <b>{terdaftar}</b> member terdaftar", "🙌", "#5B8DEF"))
kpi_grid(items)

# ----------------------------------------------------------------------------
# Highlight otomatis
# ----------------------------------------------------------------------------
st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)
monthly_tot = f.groupby(f["tanggal"].dt.to_period("M"))["jumlah"].sum()
best_m = monthly_tot.idxmax()
merch_f = f[f["sumber"] == "Merchandise"]
top_merch = merch_f.groupby("item")["qty"].sum().sort_values(ascending=False)
day_cnt = f.groupby("hari").size().reindex(HARI).dropna()
hls = [
    ("🏆", "Bulan terbaik", f"{BULAN[best_m.month - 1]} {best_m.year} · {rp(monthly_tot.max())}"),
    ("🛍️", "Merch terlaris", f"{top_merch.index[0]} · {int(top_merch.iloc[0])} pcs" if len(top_merch) else "Belum ada penjualan"),
    ("📆", "Hari tersibuk", f"{day_cnt.idxmax()} · {int(day_cnt.max())} transaksi"),
]
st.markdown(
    '<div class="hl-grid">' + "".join(
        f'<div class="hl"><div class="hl-ico">{ico}</div><div><div class="hl-t">{t}</div>'
        f'<div class="hl-v">{v}</div></div></div>' for ico, t, v in hls) + "</div>",
    unsafe_allow_html=True,
)
st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)

# ----------------------------------------------------------------------------
# Tabs
# ----------------------------------------------------------------------------
tab_ring, tab_prod, tab_mem, tab_etl = st.tabs(["✨ Ringkasan", "🛒 Produk", "👥 Member", "🛠️ Pipeline ETL"])

# ============================ RINGKASAN ============================
with tab_ring:
    left, right = st.columns([1.7, 1], gap="medium")

    with left.container(key="card_trend"):
        card_head("Pendapatan per bulan", "Ditumpuk berdasarkan sumber pendapatan")
        periods = pd.period_range(f["tanggal"].min(), f["tanggal"].max(), freq="M")
        piv = (f.groupby([f["tanggal"].dt.to_period("M"), "sumber"])["jumlah"].sum()
                 .unstack(fill_value=0).reindex(periods, fill_value=0))
        multi_year = periods[0].year != periods[-1].year
        labels = [f"{BULAN[p.month - 1]} {str(p.year)[2:]}" if multi_year else BULAN[p.month - 1] for p in periods]
        fig = go.Figure()
        for src in SOURCES:
            if src in piv.columns and src in sumber_pilih:
                fig.add_bar(x=labels, y=piv[src], name=src, marker=bar_marker(SOURCE_COLORS[src]),
                            hovertemplate=f"<b>{src}</b><br>%{{x}}: Rp %{{y:,.0f}}<extra></extra>")
        fig.update_layout(barmode="stack", bargap=0.35)
        fig.update_yaxes(tickformat=",.0f")
        st.plotly_chart(style_fig(fig, 340), width="stretch", config={"displayModeBar": False})

    with right.container(key="card_mix"):
        card_head("Komposisi pendapatan", "Siapa yang paling banyak nyumbang?")
        src_vals = [by_src.get(s, 0.0) for s in SOURCES]
        fig = go.Figure(go.Pie(
            labels=SOURCES, values=src_vals, hole=0.66, sort=False,
            marker=dict(colors=[SOURCE_COLORS[s] for s in SOURCES], line=dict(color="white", width=3)),
            textinfo="percent", textfont=dict(color="white", size=12.5),
            hovertemplate="<b>%{label}</b><br>Rp %{value:,.0f} (%{percent})<extra></extra>",
        ))
        fig.add_annotation(text=f"<b>{rp(total)}</b><br><span style='font-size:11px;color:{MUTED}'>total</span>",
                           showarrow=False, font=dict(size=17, color=INK))
        style_fig(fig, 340)
        fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.02, x=0.5, xanchor="center"))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    left2, right2 = st.columns([1, 1.7], gap="medium")

    with left2.container(key="card_day"):
        card_head("Ritme mingguan", "Jumlah transaksi per hari — weekend diberi warna beda")
        dd = f.groupby("hari").agg(n=("jumlah", "size"), rev=("jumlah", "sum")).reindex(HARI, fill_value=0)
        fig = go.Figure(go.Bar(
            x=[h[:3] for h in HARI], y=dd["n"], customdata=dd["rev"],
            marker=bar_marker([CORAL if h in ("Sabtu", "Minggu") else VIOLET for h in HARI]),
            hovertemplate="<b>%{x}</b><br>%{y} transaksi<br>Rp %{customdata:,.0f}<extra></extra>",
        ))
        fig.update_layout(bargap=0.3)
        fig.update_yaxes(dtick=1)
        st.plotly_chart(style_fig(fig, 300, legend=False), width="stretch", config={"displayModeBar": False})

    with right2.container(key="card_cum"):
        card_head("Perjalanan pendapatan", "Akumulasi total pendapatan dari waktu ke waktu")
        daily = f.groupby("tanggal")["jumlah"].sum().sort_index()
        cum = daily.cumsum()
        fig = go.Figure(go.Scatter(
            x=cum.index, y=cum.values, mode="lines+markers", line=dict(color=VIOLET, width=3, shape="spline"),
            marker=dict(size=7, color="white", line=dict(color=VIOLET, width=2.5)),
            fill="tozeroy", fillcolor="rgba(124,92,252,.12)",
            hovertemplate="%{x|%d %b %Y}<br>Akumulasi: Rp %{y:,.0f}<extra></extra>",
        ))
        fig.update_yaxes(tickformat=",.0f")
        st.plotly_chart(style_fig(fig, 300, legend=False), width="stretch", config={"displayModeBar": False})

# ============================ PRODUK ============================
with tab_prod:
    def product_chart(src: str, value_col: str, unit: str, key: str, title: str, sub: str, col) -> None:
        with col.container(key=key):
            card_head(title, sub)
            d = f[f["sumber"] == src]
            if d.empty:
                st.caption("Belum ada data untuk sumber ini.")
                return
            g = (d.groupby("item").agg(rev=("jumlah", "sum"), qty=("qty", "sum"), n=("jumlah", "size"))
                   .sort_values(value_col))
            vals = g[value_col]
            fig = go.Figure(go.Bar(
                y=g.index, x=vals, orientation="h", marker=bar_marker(SOURCE_COLORS[src]),
                text=[f"{int(v)} {unit}" if value_col == "qty" else rp(v) for v in vals],
                textposition="outside", cliponaxis=False, customdata=g[["rev", "qty"]],
                hovertemplate="<b>%{y}</b><br>Rp %{customdata[0]:,.0f}<br>%{customdata[1]} unit<extra></extra>",
            ))
            fig.update_layout(bargap=0.38)
            fig.update_xaxes(visible=False, range=[0, vals.max() * 1.35])
            fig.update_yaxes(showgrid=False)
            st.plotly_chart(style_fig(fig, 280, legend=False), width="stretch", config={"displayModeBar": False})

    c1, c2, c3 = st.columns(3, gap="medium")
    product_chart("Membership", "rev", "x", "card_p1", "💎 Paket membership", "Pendapatan per paket", c1)
    product_chart("Day Pass", "rev", "x", "card_p2", "🎟️ Kategori day pass", "Pendapatan per kategori", c2)
    product_chart("Merchandise", "qty", "pcs", "card_p3", "👕 Merchandise", "Unit terjual per produk", c3)

    with st.container(key="card_ptable"):
        card_head("Detail semua produk", "Urut dari kontribusi terbesar")
        t = (f.groupby(["sumber", "item"]).agg(trx=("jumlah", "size"), unit=("qty", "sum"), rev=("jumlah", "sum"))
               .reset_index().sort_values("rev", ascending=False))
        t["kontribusi"] = t["rev"] / total * 100
        show = pd.DataFrame({
            "Sumber": t["sumber"].map(lambda s: f"{SOURCE_ICONS[s]} {s}"),
            "Produk": t["item"], "Transaksi": t["trx"], "Unit": t["unit"],
            "Pendapatan": t["rev"].map(lambda v: rp(v, False)), "Kontribusi": t["kontribusi"],
        })
        st.dataframe(
            show, hide_index=True, width="stretch",
            column_config={"Kontribusi": st.column_config.ProgressColumn(
                "Kontribusi", min_value=0, max_value=100, format="%.0f%%")},
        )

# ============================ MEMBER ============================
with tab_mem:
    g = (f.groupby(["member_key", "member", "kode_pos", "sumber"])["jumlah"].sum().unstack("sumber", fill_value=0))
    for s in SOURCES:
        if s not in g.columns:
            g[s] = 0.0
    g["total"] = g[SOURCES].sum(axis=1)
    meta = f.groupby("member_key").agg(trx=("jumlah", "size"), terakhir=("tanggal", "max"))
    g = g.reset_index().merge(meta, on="member_key").sort_values("total", ascending=False)
    walk = g[g["member"].eq(WALKIN)]
    g = g[~g["member"].eq(WALKIN)].reset_index(drop=True)  # peringkat hanya untuk member asli

    left, right = st.columns([1.15, 1], gap="medium")

    with left.container(key="card_top"):
        card_head("Top spender", "Total belanja per member, dipecah per sumber")
        top = g.head(8).iloc[::-1]
        fig = go.Figure()
        for s in SOURCES:
            fig.add_bar(y=top["member"], x=top[s], name=s, orientation="h", marker=bar_marker(SOURCE_COLORS[s]),
                        hovertemplate=f"<b>{s}</b><br>%{{y}}: Rp %{{x:,.0f}}<extra></extra>")
        fig.update_layout(barmode="stack", bargap=0.36)
        fig.update_xaxes(tickformat=",.0f")
        fig.update_yaxes(showgrid=False)
        st.plotly_chart(style_fig(fig, 340), width="stretch", config={"displayModeBar": False})

    with right.container(key="card_zip"):
        card_head("Sebaran area", "Pendapatan dari member per kode pos")
        z = g.groupby("kode_pos")["total"].sum().sort_values()
        if z.empty:
            st.caption("Belum ada data member.")
        else:
            fig = go.Figure(go.Bar(
                y=z.index, x=z.values, orientation="h", marker=bar_marker(AMBER),
                text=[rp(v) for v in z.values], textposition="outside", cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>Rp %{x:,.0f}<extra></extra>",
            ))
            fig.update_layout(bargap=0.4)
            fig.update_xaxes(visible=False, range=[0, z.max() * 1.35])
            fig.update_yaxes(showgrid=False, type="category")
            st.plotly_chart(style_fig(fig, 340, legend=False), width="stretch", config={"displayModeBar": False})

    with st.container(key="card_board"):
        card_head("Papan peringkat member", "Siapa yang paling loyal bulan-bulan ini 🔥")
        medals = ["🥇", "🥈", "🥉"]
        board = pd.DataFrame({
            "#": [medals[i] if i < 3 else str(i + 1) for i in range(len(g))],
            "Member": g["member"], "Kode pos": g["kode_pos"],
            "Total belanja": g["total"].map(lambda v: rp(v, False)),
            "Kontribusi": g["total"] / total * 100, "Transaksi": g["trx"],
            "Terakhir aktif": g["terakhir"].map(tgl),
        })
        st.dataframe(
            board, hide_index=True, width="stretch",
            column_config={"Kontribusi": st.column_config.ProgressColumn(
                "Kontribusi", min_value=0, max_value=100, format="%.0f%%")},
        )
        if len(walk):
            st.caption(f"🚶 Transaksi walk-in (tanpa member): {rp(walk['total'].sum(), False)} · "
                       f"{int(walk['trx'].sum())} transaksi — tidak ikut peringkat.")
        tanpa = terdaftar - aktif
        if tanpa > 0:
            st.caption(f"💤 {tanpa} member terdaftar belum bertransaksi pada periode ini — kandidat bagus untuk promo comeback!")

# ============================ PIPELINE ETL ============================
def parse_etl_log(text: str) -> list[dict]:
    runs = []
    for chunk in re.split(r"PIPELINE START:\s*", text)[1:]:
        start = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", chunk)
        dur = re.search(r"Durasi\s*:\s*([\d.]+)", chunk)
        status = re.search(r"STATUS\s*:\s*(.+)", chunk)
        val = re.search(r"\[VALIDATE\]\s*(\d+) dari (\d+) check PASS", chunk)
        load_rows = {t: int(n) for stg, t, n in re.findall(r"\[(EXTRACT|TRANSFORM|LOAD)\]\s+(\w+)\s+(\d+) baris", chunk)
                     if stg == "LOAD"}
        runs.append({
            "mulai": pd.Timestamp(start.group(1)) if start else pd.NaT,
            "durasi": float(dur.group(1)) if dur else None,
            "status": status.group(1).strip() if status else "Tidak selesai",
            "ok": bool(status and status.group(1).strip().startswith("SUKSES")),
            "pass": int(val.group(1)) if val else None,
            "total_check": int(val.group(2)) if val else None,
            "load_rows": load_rows,
        })
    return runs


@st.cache_data(ttl=60, show_spinner=False)
def read_log(path: str, mtime: float) -> list[dict]:  # noqa: ARG001  (mtime = kunci cache)
    return parse_etl_log(Path(path).read_text(encoding="utf-8", errors="replace"))


with tab_etl:
    if not LOG_PATH.exists():
        st.info("File `logs/etl.log` belum ketemu. Jalankan `python -m etl.main` sekali, lalu refresh halaman ini 🙂")
    else:
        runs = read_log(str(LOG_PATH), LOG_PATH.stat().st_mtime)
        if not runs:
            st.info("Log ada, tapi belum ada run pipeline yang tercatat.")
        else:
            last = runs[-1]
            ok_runs = sum(r["ok"] for r in runs)
            vtxt = f"{last['pass']}/{last['total_check']}" if last["pass"] is not None else "-"
            kpi_grid([
                kpi("Run terakhir", tgl(last["mulai"]) if pd.notna(last["mulai"]) else "-",
                    f"pukul {last['mulai']:%H:%M}" if pd.notna(last["mulai"]) else "", "🕒", VIOLET),
                kpi("Status", "Sukses ✅" if last["ok"] else "Gagal ❌",
                    "Semua tahap lolos" if last["ok"] else last["status"], "🚦", TEAL if last["ok"] else CORAL),
                kpi("Durasi", f"{last['durasi']:.2f} dtk" if last["durasi"] is not None else "-",
                    "waktu eksekusi pipeline", "⏱️", AMBER),
                kpi("Validasi", vtxt, f"<b>{ok_runs}</b> dari {len(runs)} run sukses", "🧪", "#5B8DEF"),
            ])
            st.markdown("<div style='height:16px'></div>", unsafe_allow_html=True)

            l, r = st.columns([1.2, 1], gap="medium")
            with l.container(key="card_dur"):
                card_head("Durasi tiap run", "Hijau = sukses, merah = gagal")
                hist = pd.DataFrame(runs)
                fig = go.Figure(go.Bar(
                    x=[f"{m.day} {BULAN[m.month - 1]} {m:%H:%M}" if pd.notna(m) else "?" for m in hist["mulai"]],
                    y=hist["durasi"].fillna(0),
                    marker=bar_marker([TEAL if o else CORAL for o in hist["ok"]]),
                    hovertemplate="%{x}<br>%{y:.2f} detik<extra></extra>",
                ))
                fig.update_layout(bargap=0.4)
                fig.update_yaxes(title="detik")
                st.plotly_chart(style_fig(fig, 300, legend=False), width="stretch", config={"displayModeBar": False})

            with r.container(key="card_rows"):
                card_head("Isi data warehouse", "Jumlah baris per tabel pada load terakhir")
                lr = pd.Series(last["load_rows"]).sort_values() if last["load_rows"] else pd.Series(dtype=int)
                if lr.empty:
                    st.caption("Belum ada ringkasan baris untuk run ini.")
                else:
                    fig = go.Figure(go.Bar(
                        y=lr.index, x=lr.values, orientation="h", marker=bar_marker(VIOLET),
                        text=lr.values, textposition="outside", cliponaxis=False,
                        hovertemplate="<b>%{y}</b><br>%{x} baris<extra></extra>",
                    ))
                    fig.update_layout(bargap=0.35)
                    if lr.max() > 100 * max(lr.min(), 1):  # rentang lebar (mis. dim_date) -> skala log
                        fig.update_xaxes(visible=False, type="log", range=[0, math.log10(lr.max()) + 0.4])
                    else:
                        fig.update_xaxes(visible=False, range=[0, lr.max() * 1.25])
                    fig.update_yaxes(showgrid=False)
                    st.plotly_chart(style_fig(fig, 300, legend=False), width="stretch", config={"displayModeBar": False})

            with st.container(key="card_hist"):
                card_head("Riwayat run", "Terbaru di paling atas")
                table = pd.DataFrame({
                    "Mulai": [f"{m.day} {BULAN[m.month - 1]} {m.year} {m:%H:%M:%S}" if pd.notna(m) else "-"
                              for m in hist["mulai"]],
                    "Status": hist["ok"].map(lambda o: "✅ Sukses" if o else "❌ Gagal"),
                    "Durasi (dtk)": [r["durasi"] for r in runs],
                    "Check PASS": [f"{r['pass']}/{r['total_check']}" if r["pass"] is not None else "-" for r in runs],
                    "Total baris di-load": [sum(r["load_rows"].values()) for r in runs],
                }).iloc[::-1]
                st.dataframe(table, hide_index=True, width="stretch",
                             column_config={"Durasi (dtk)": st.column_config.NumberColumn(format="%.2f")})

st.markdown('<div class="foot">Dibuat dengan Streamlit &amp; Plotly · data dari <b>dw_db</b> 💜</div>',
            unsafe_allow_html=True)