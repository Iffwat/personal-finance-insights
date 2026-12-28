"""Shared look and feel: page CSS, page banners and chart colours.

Light and dark mode are chosen in Streamlit's own ⋮ menu (base colours are
in .streamlit/config.toml). Switching does not rerun the app, so nothing
here depends on which mode is active: text inherits the page colour, tints
are see-through mixes of the accent colours, and the banners carry their
own white-on-gradient colours. Each menu section has its own accent pair,
which the banner, metrics, section headings and sidebar pick up.
"""
from pathlib import Path

import streamlit as st

from ui.motion import CSS as MOTION_CSS, apply_motion

# Colours used inside charts. None means "let Streamlit's theme decide".
THEME = {
    "text": None,
    "muted": "#8899aa",
    "strong": "#888888",
    "grid": "rgba(128,128,128,0.18)",
    "grid_faint": "rgba(128,128,128,0.10)",
    "line": "rgba(128,128,128,0.5)",
    "line_faint": "rgba(128,128,128,0.18)",
    "fill_faint": "rgba(128,128,128,0.14)",
}
PAL = ["#7c5cff", "#00b894", "#0984e3", "#f39c12",
       "#e84393", "#00cec9", "#e17055", "#6c5ce7"]
DARK = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter"),
    margin=dict(t=50, l=10, r=10, b=10),
    colorway=PAL,
)

# Banner gradient for each menu section.
SECTION_COLORS = {
    "sec_home": ("#7c5cff", "#00c2ff"),
    "sec_dashboard": ("#00b894", "#0984e3"),
    "sec_planning": ("#a55eea", "#f368e0"),
    "sec_admin": ("#f39c12", "#e1557b"),
    "sec_data": ("#4b7bec", "#2bcbba"),
}

LOGO = Path(__file__).resolve().parent.parent / "assets" / "logo.svg"

CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;800&display=swap');
  html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
  :root { --accent-a: #7c5cff; --accent-b: #00c2ff; }
  .block-container { padding-top: 4rem; }

  /* Page banner */
  .hero {
      position: relative; overflow: hidden;
      display: flex; gap: 1.1rem; align-items: center;
      padding: 1.4rem 1.6rem; margin: 0 0 1.1rem; border-radius: 22px;
      background: linear-gradient(120deg, var(--accent-a), var(--accent-b));
      box-shadow: 0 12px 32px color-mix(in srgb, var(--accent-a) 30%, transparent);
  }
  .hero::before, .hero::after {
      content: ""; position: absolute; border-radius: 50%;
      background: rgba(255,255,255,0.13);
  }
  .hero::before { width: 230px; height: 230px; right: -60px; top: -90px; }
  .hero::after  { width: 130px; height: 130px; right: 120px; bottom: -80px; }
  .hero-icon {
      flex: none; width: 3.5rem; height: 3.5rem; display: grid; place-items: center;
      font-size: 1.9rem; border-radius: 16px;
      background: rgba(255,255,255,0.22); backdrop-filter: blur(4px);
  }
  .hero-title { color: #fff; font-size: 1.8rem; font-weight: 800; line-height: 1.15; }
  .hero-sub   { color: rgba(255,255,255,0.9); font-size: .93rem; margin-top: .25rem; }

  /* Sidebar: a soft wash of the page accent, and a highlighted current page */
  [data-testid="stSidebar"] {
      background-image: linear-gradient(180deg,
          color-mix(in srgb, var(--accent-a) 16%, transparent) 0%, transparent 55%);
  }
  [data-testid="stSidebarNavLink"][aria-current="page"] {
      background: linear-gradient(90deg,
          color-mix(in srgb, var(--accent-a) 30%, transparent),
          color-mix(in srgb, var(--accent-b) 12%, transparent));
  }

  /* Built-in metrics become coloured tiles, colour changing along a row */
  [data-testid="stMetric"] {
      --m: var(--accent-a);
      background: linear-gradient(145deg,
          color-mix(in srgb, var(--m) 15%, transparent),
          color-mix(in srgb, var(--m) 4%, transparent));
      border: 1px solid color-mix(in srgb, var(--m) 28%, transparent);
      border-left: 5px solid var(--m);
      border-radius: 14px; padding: .75rem 1rem;
  }
  [data-testid="stColumn"]:nth-child(4n+2) [data-testid="stMetric"] { --m: var(--accent-b); }
  [data-testid="stColumn"]:nth-child(4n+3) [data-testid="stMetric"] { --m: #f39c12; }
  [data-testid="stColumn"]:nth-child(4n+4) [data-testid="stMetric"] { --m: #e84393; }
  [data-testid="stMetricValue"] { font-weight: 700; }

  /* KPI cards (Cash Flow, Monthly, Home): colour follows the meaning */
  .kpi-grid { display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.5rem; }
  .kpi-card {
      --c: #7c5cff;
      flex: 1; min-width: 150px;
      background: linear-gradient(150deg,
          color-mix(in srgb, var(--c) 18%, transparent),
          color-mix(in srgb, var(--c) 3%, transparent));
      border: 1px solid color-mix(in srgb, var(--c) 30%, transparent);
      border-top: 4px solid var(--c);
      border-radius: 18px; padding: 1.05rem 1.25rem;
      transition: transform .2s, box-shadow .2s;
  }
  .kpi-card:hover {
      transform: translateY(-4px);
      box-shadow: 0 10px 26px color-mix(in srgb, var(--c) 28%, transparent);
  }
  .kpi-card:has(.kpi-value.positive) { --c: #00b37a; }
  .kpi-card:has(.kpi-value.negative) { --c: #e8384f; }
  .kpi-card:has(.kpi-value.savings)  { --c: #0096c7; }
  .kpi-card:has(.kpi-value.neutral)  { --c: #7c5cff; }
  .kpi-icon  { font-size: 1.05rem; font-weight: 700; margin-bottom: .35rem; }
  .kpi-label { font-size: .72rem; opacity: .7; letter-spacing: .08em;
               text-transform: uppercase; margin-bottom: .2rem; }
  .kpi-value { font-size: 1.55rem; font-weight: 800; }
  .kpi-sub   { font-size: .78rem; margin-top: .25rem; }
  .positive  { color: #00a873; }
  .negative  { color: #e8384f; }
  .neutral   { color: #7c5cff; }
  .savings   { color: #0096c7; }

  /* Section headings */
  .section-header, .section-header-week {
      display: inline-block; font-size: 1.02rem; font-weight: 700;
      padding: .35rem .95rem; margin: 1.4rem 0 .8rem; border-radius: 10px;
      border-left: 4px solid var(--accent-a);
      background: linear-gradient(90deg,
          color-mix(in srgb, var(--accent-a) 18%, transparent), transparent);
  }
  .section-header-week { border-left-color: #f39c12;
      background: linear-gradient(90deg, color-mix(in srgb, #f39c12 18%, transparent), transparent); }
  [data-testid="stHeading"] h3 {
      border-bottom: 3px solid transparent;
      border-image: linear-gradient(90deg, var(--accent-a), var(--accent-b), transparent) 1;
      padding-bottom: .3rem;
  }
  .fancy-divider {
      height: 2px; margin: 1.6rem 0; border-radius: 2px;
      background: linear-gradient(to right, transparent,
          color-mix(in srgb, var(--accent-a) 55%, transparent),
          color-mix(in srgb, var(--accent-b) 55%, transparent), transparent);
  }

  /* Home cards: bordered containers with key card_<name> */
  [class*="st-key-card_"] {
      --c: var(--accent-a);
      background: linear-gradient(160deg,
          color-mix(in srgb, var(--c) 14%, transparent),
          color-mix(in srgb, var(--c) 2%, transparent) 70%);
      border-top: 4px solid var(--c) !important;
  }
  .st-key-card_budgets { --c: #f39c12; }
  .st-key-card_bills   { --c: #0984e3; }
  .st-key-card_claims  { --c: #a55eea; }
  .st-key-card_tax     { --c: #00b894; }
  .st-key-card_goals   { --c: #e84393; }
  .card-title { display: flex; align-items: center; gap: .55rem;
                font-weight: 700; font-size: 1.02rem; }
  .card-icon {
      width: 2rem; height: 2rem; display: grid; place-items: center; border-radius: 10px;
      font-size: 1.05rem; background: color-mix(in srgb, var(--c, #7c5cff) 22%, transparent);
  }

  .muted-note { opacity: .7; font-size: .86rem; }
  .scope-badge {
      display: inline-block; padding: .2rem .75rem; margin-bottom: .7rem;
      border-radius: 20px; font-size: .78rem; font-weight: 600;
      color: var(--accent-a);
      background: color-mix(in srgb, var(--accent-a) 12%, transparent);
      border: 1px solid color-mix(in srgb, var(--accent-a) 35%, transparent);
  }
</style>
"""


def apply_theme():
    st.markdown(CSS + MOTION_CSS, unsafe_allow_html=True)
    apply_motion()
    if LOGO.exists():
        st.logo(str(LOGO), size="large")


def page_header(title, subtitle=None, section="sec_home", icon="💹"):
    """A gradient banner in the section's colours; also sets the page accent."""
    a, b = SECTION_COLORS.get(section, SECTION_COLORS["sec_home"])
    sub = f'<div class="hero-sub">{subtitle}</div>' if subtitle else ""
    st.markdown(
        f"<style>:root {{ --accent-a: {a}; --accent-b: {b}; }}</style>"
        f'<div class="hero"><div class="hero-icon">{icon}</div>'
        f'<div><div class="hero-title">{title}</div>{sub}</div></div>',
        unsafe_allow_html=True,
    )
