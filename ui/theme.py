"""Shared look and feel: page CSS, header and Plotly dark layout."""
import streamlit as st

CSS = """
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');
  html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

  /* KPI Cards */
  .kpi-grid { display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.5rem; }
  .kpi-card {
      flex: 1; min-width: 145px;
      background: linear-gradient(135deg, #1e2130 0%, #252b3b 100%);
      border-radius: 16px; padding: 1.1rem 1.3rem;
      border: 1px solid rgba(255,255,255,0.07);
      box-shadow: 0 4px 24px rgba(0,0,0,0.35);
      transition: transform .2s, box-shadow .2s;
  }
  .kpi-card:hover { transform: translateY(-4px); box-shadow: 0 8px 32px rgba(0,0,0,0.5); }
  .kpi-icon  { font-size: 1.3rem; margin-bottom: .35rem; }
  .kpi-label { font-size: .72rem; color: #8899aa; letter-spacing: .08em;
               text-transform: uppercase; margin-bottom: .2rem; }
  .kpi-value { font-size: 1.5rem; font-weight: 700; color: #ffffff; }
  .kpi-sub   { font-size: .76rem; margin-top: .25rem; }
  .positive  { color: #00e396; }
  .negative  { color: #ff4560; }
  .neutral   { color: #775dd0; }
  .savings   { color: #00b4d8; }

  /* Section headers */
  .section-header {
      font-size: 1.0rem; font-weight: 600; color: #c8d6e5;
      border-left: 3px solid #00e396; padding-left: .6rem;
      margin: 1.4rem 0 .7rem;
  }
  .section-header-week {
      font-size: 1.0rem; font-weight: 600; color: #c8d6e5;
      border-left: 3px solid #feb019; padding-left: .6rem;
      margin: 1.4rem 0 .7rem;
  }

  /* Divider */
  .fancy-divider {
      height: 1px;
      background: linear-gradient(to right, transparent,
                  rgba(255,255,255,0.12), transparent);
      margin: 1.4rem 0;
  }

  /* Filter badge */
  .filter-badge {
      display: inline-block; padding: .25rem .7rem;
      background: rgba(119,93,208,0.2); border: 1px solid #775dd0;
      border-radius: 20px; font-size: .78rem; color: #c8d6e5;
      margin: .15rem;
  }
</style>
"""

HEADER = """
<div style="padding:1rem 0 .4rem;">
  <h1 style="font-size:2.1rem;font-weight:700;margin:0;">Bank Statement Analyzer</h1>
  <p style="color:#8899aa;margin:.3rem 0 0;">
    Upload your PDF bank statements for rich financial insights.
  </p>
</div>
"""

# Plotly dark layout shared by all charts.
DARK = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter", color="#c8d6e5"),
    margin=dict(t=50, l=10, r=10, b=10),
)
PAL = ["#00e396", "#775dd0", "#feb019", "#ff4560",
       "#008ffb", "#00cec9", "#e17055", "#74b9ff"]


def apply_theme():
    st.markdown(CSS, unsafe_allow_html=True)


def render_header():
    st.markdown(HEADER, unsafe_allow_html=True)
    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
