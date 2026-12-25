"""Allocate money page: plan what a lump of extra money will be used for."""
import pandas as pd
import streamlit as st

from analysis.allocation import SOURCES, clean_items, suggest_split, summarise
from analysis.income import complete_months, month_flows, profile
from analysis.insights import latest_balance, tabung_balance
from storage.database import delete_plan, load_claims, load_plans, save_plan
from ui.common import metric_grid, rm


def _from_statements(clean_df):
    """(emergency savings, monthly essential spending) as far as statements show."""
    if clean_df.empty:
        return 0.0, 0.0
    claims = load_claims()
    flows = month_flows(clean_df, claims.loc[claims["status"] != "rejected", "tx_hash"])
    info = profile(complete_months(flows, clean_df["Date"].max()))
    savings = max(float(latest_balance(clean_df) or 0), 0.0) + max(tabung_balance(clean_df), 0.0)
    return round(savings, 2), round(info["essential_spend"] or 0.0, 2)


def render(*, clean_df):
    st.caption(
        "Got extra money? Write down what each part of it is for. This is only a plan: "
        "it does not move money or change your transactions, budgets or goals."
    )
    if notice := st.session_state.pop("plan_notice", None):
        st.success(notice)
    _new_plan()
    plans = load_plans()
    known = _from_statements(clean_df) if plans else (0.0, 0.0)
    if not plans:
        st.info("No plans yet. Add one above.")
    for plan in plans:
        _plan(plan, known)


def _new_plan():
    with st.form("plan_new", clear_on_submit=True):
        name = st.text_input("What is this money?", placeholder="e.g. Year-end bonus")
        total = st.number_input("Amount (RM)", min_value=0.0, step=100.0)
        if st.form_submit_button("Start plan", type="primary"):
            try:
                save_plan(name, total, [])
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.rerun()


def _suggestion(plan, total, known):
    """Suggested split; returns True once the user asks to use it."""
    key = f"plan_{plan['id']}"
    savings_known, essentials_known = known
    with st.expander("Suggested split (general guidance)"):
        left, right = st.columns(2)
        debt = left.number_input("High-interest debt you owe (RM)", min_value=0.0, step=100.0,
                                 key=f"{key}_debt", help="Credit cards and other debt at about 8% a year or more.")
        savings = right.number_input("Emergency savings you have (RM)", min_value=0.0, value=savings_known,
                                     step=500.0, key=f"{key}_savings")
        essentials = left.number_input("Essential spending a month (RM)", min_value=0.0,
                                       value=essentials_known, step=100.0, key=f"{key}_essentials")
        months = right.slider("Months of emergency fund", 3, 6, 6, key=f"{key}_months")
        other = st.slider("Share for other things or to enjoy (%)", 0, 100, 20, step=5, key=f"{key}_other")
        parts = suggest_split(total, debt, savings, essentials, months, other)
        st.dataframe(
            pd.DataFrame(parts), hide_index=True, width="stretch",
            column_config={
                "purpose": "For what",
                "amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
                "percent": st.column_config.NumberColumn("Share", format="%.1f%%"),
            },
        )
        if not essentials:
            st.warning("Enter your essential spending, or nothing is set aside for emergencies.")
        st.caption("Savings and spending are estimated from your statements where possible, so check them. "
                   "Order: the share for other things comes off first, then debt, emergency fund, investing. "
                   "The sources support that order of debt, emergency and investing, and the 3 to 6 months. "
                   "The 20% share is this app's default, not from a source. Not licensed financial advice.")
        st.markdown("\n".join(f"- [{name}]({url}): {point}" for name, url, point in SOURCES))
        if plan["items"]:
            st.caption("Using it replaces the rows below.")
        if st.button("Use this split", key=f"{key}_use", disabled=total <= 0):
            rows = [{"purpose": p["purpose"], "amount": p["amount"], "done": False}
                    for p in parts if p["amount"] > 0]
            return rows
    return None


def _plan(plan, known):
    key = f"plan_{plan['id']}"
    with st.container(border=True):
        left, right = st.columns([3, 2])
        name = left.text_input("Plan name", value=plan["name"], key=f"{key}_name")
        total = right.number_input("Amount (RM)", min_value=0.0, value=float(plan["total"]),
                                   step=100.0, key=f"{key}_total")
        rows = _suggestion(plan, total, known)
        if rows is not None:
            try:
                save_plan(name, total, rows, plan_id=plan["id"])
            except ValueError as exc:
                st.error(str(exc))
            else:
                # A new key makes the table show the new rows, not old edits.
                st.session_state[f"{key}_rev"] = st.session_state.get(f"{key}_rev", 0) + 1
                st.rerun()
        table = pd.DataFrame(plan["items"], columns=["purpose", "amount", "done"]).astype(
            {"purpose": "object", "amount": "float", "done": "bool"})
        edited = st.data_editor(
            table, num_rows="dynamic", hide_index=True, width="stretch", key=f"{key}_items_{st.session_state.get(f'{key}_rev', 0)}",
            column_config={
                "purpose": st.column_config.TextColumn("For what"),
                "amount": st.column_config.NumberColumn("Amount (RM)", min_value=0.0, format="%.2f"),
                "done": st.column_config.CheckboxColumn("Done", default=False),
            },
        )
        try:
            items = clean_items(edited.to_dict("records"))
        except ValueError as exc:
            items = None
            st.error(str(exc))
        if items is not None:
            totals = summarise(total, items)
            metric_grid([
                ("Allocated", rm(totals["allocated"])),
                ("Left to allocate", rm(totals["left"])),
            ])
            if totals["left"] < 0:
                st.warning(f"You have allocated {rm(-totals['left'])} more than you have.")
            elif totals["left"] == 0 and items:
                st.success("Every ringgit has a purpose.")
            if totals["used"]:
                st.caption(f"Marked done: {rm(totals['used'])} of {rm(totals['allocated'])}.")

        save, remove = st.columns([4, 1])
        if save.button("Save plan", key=f"{key}_save", type="primary", disabled=items is None):
            try:
                save_plan(name, total, items, plan_id=plan["id"])
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.session_state["plan_notice"] = f"Saved {name.strip()}."
                st.rerun()
        with remove.popover("Delete"):
            st.write("Delete this plan?")
            if st.button("Yes, delete", key=f"{key}_delete"):
                delete_plan(plan["id"])
                st.rerun()
