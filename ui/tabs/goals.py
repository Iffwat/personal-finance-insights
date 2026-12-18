"""Savings goals tab."""
import datetime as _dt

import pandas as pd
import streamlit as st

from analysis.insights import goal_progress, tabung_balance
from storage.database import delete_goal, load_goals, save_goal

SOURCE_LABELS = {
    "tabung": "Future / Tabung balance (tracked automatically)",
    "manual": "Amount I enter myself",
}


def render(*, clean_df):
    st.subheader("Savings Goals")
    st.caption(
        "Track goals against your Future / Tabung deposits (worked out from "
        "your statements) or an amount you update yourself."
    )
    st.metric("Net moved into Future / Tabung (all imported statements)",
              f"RM {tabung_balance(clean_df):,.2f}")

    goals = load_goals()
    if goals.empty:
        st.info("No goals yet. Add one below.")
    for _, goal in goals.iterrows():
        progress = goal_progress(goal, clean_df)
        with st.container(border=True):
            top_l, top_r = st.columns([4, 1])
            top_l.markdown(f"**{goal['name']}** — {progress['status']}")
            if top_r.button("Delete", key=f"goal_del_{goal['id']}"):
                delete_goal(goal["id"])
                st.rerun()
            st.progress(
                progress["percent"] / 100,
                text=f"RM {progress['saved']:,.2f} of RM {progress['target']:,.2f} "
                     f"({progress['percent']:.0f}%)",
            )
            details = []
            target_date = pd.to_datetime(goal["target_date"], errors="coerce")
            if pd.notna(target_date):
                details.append(f"Target date {target_date:%d %b %Y}")
            if progress["monthly_needed"] is not None:
                details.append(f"needs RM {progress['monthly_needed']:,.2f}/month")
            if progress["monthly_rate"] is not None:
                details.append(f"recent pace RM {progress['monthly_rate']:,.2f}/month")
            if details:
                st.caption(" · ".join(details))
            if goal["source"] == "manual":
                with st.form(f"goal_update_{goal['id']}"):
                    amount = st.number_input(
                        "Saved so far (RM)", min_value=0.0,
                        value=float(goal["manual_amount"] or 0), step=50.0,
                    )
                    if st.form_submit_button("Update"):
                        save_goal(goal["name"], goal["target_amount"],
                                  goal["target_date"] if pd.notna(goal["target_date"]) else None,
                                  "manual", amount, goal_id=goal["id"])
                        st.rerun()

    st.markdown("### Add a goal")
    with st.form("goal_new", clear_on_submit=True):
        name = st.text_input("Goal name", placeholder="e.g. Emergency fund")
        target = st.number_input("Target amount (RM)", min_value=0.0, step=100.0)
        has_date = st.checkbox("Set a target date")
        target_date = st.date_input(
            "Target date", value=_dt.date.today().replace(day=1) + _dt.timedelta(days=365),
        )
        source = st.radio("Progress comes from", list(SOURCE_LABELS),
                          format_func=SOURCE_LABELS.get)
        manual_amount = st.number_input("Saved so far (RM, for 'Amount I enter myself')",
                                        min_value=0.0, step=50.0)
        if st.form_submit_button("Add goal", type="primary"):
            try:
                save_goal(name, target, target_date.isoformat() if has_date else None,
                          source, manual_amount)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.rerun()
