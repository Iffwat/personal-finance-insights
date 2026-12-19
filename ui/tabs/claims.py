"""Work claims tab: expenses paid for an employer and their repayment."""
import pandas as pd
import streamlit as st

from analysis.claims import (
    MATCH_WINDOW_DAYS, claim_table, claims_overview, match_payment, reimbursement_payments,
)
from storage.database import (
    link_claims, load_claims, set_claim_status, set_claimed, unlink_payment,
)

CLAIMABLE_TYPES = ("Expense", "External Transfer", "Investment")


def _flash(message):
    st.session_state["claims_notice"] = message
    st.rerun()


def _label(row):
    return f"{row['Date']:%d %b %Y} · {row['Description'][:45]} · RM {row['Amount']:,.2f}"


def render(*, clean_df):
    st.caption(
        "Mark expenses you paid for work, then link each reimbursement you receive "
        "to the claims it paid. Reimbursements are transactions of type "
        "Reimbursement; if a repayment is missing, change its type in Review & Edit."
    )
    if notice := st.session_state.pop("claims_notice", None):
        st.success(notice)

    table = claim_table(clean_df, load_claims())
    payments = reimbursement_payments(clean_df, table)
    stats = claims_overview(table, payments)

    c1, c2 = st.columns(2)
    c3, c4 = st.columns(2)
    c1.metric("Owed to you", f"RM {stats['outstanding']:,.2f}",
              help=f"{stats['unpaid_count']} unpaid claim(s)")
    c2.metric("Oldest unpaid claim", f"{stats['oldest_days']} days")
    c3.metric("Repaid (linked to claims)", f"RM {stats['paid_total']:,.2f}")
    c4.metric("Reimbursements not linked yet", f"RM {stats['unmatched_received']:,.2f}")

    _unpaid(table)
    _match(table, payments)
    _mark(clean_df, table)


def _unpaid(table):
    st.markdown("#### Unpaid claims")
    open_rows = table[table["Status"].isin(["Unpaid", "Rejected"])].reset_index(drop=True)
    if open_rows.empty:
        st.caption("No unpaid claims. Mark expenses as claims at the bottom of this tab.")
    else:
        view = pd.DataFrame({
            "Remove": False,
            "Won't be repaid": open_rows["Status"] == "Rejected",
            "Date": open_rows["Date"].dt.date,
            "Amount": open_rows["Amount"],
            "Days waiting": open_rows["Days waiting"],
            "Description": open_rows["Description"],
        })
        edited = st.data_editor(
            view, hide_index=True, width="stretch",
            disabled=["Date", "Description", "Amount", "Days waiting"],
            column_config={"Amount": st.column_config.NumberColumn(format="RM %.2f")},
            key="claims_unpaid_editor",
        )
        if st.button("Save changes", key="claims_unpaid_save"):
            removed = open_rows.loc[edited["Remove"], "tx_hash"].tolist()
            set_claimed(removed, False)
            changed = 0
            for i, row in edited[~edited["Remove"]].iterrows():
                if row["Won't be repaid"] != view.loc[i, "Won't be repaid"]:
                    set_claim_status(open_rows.loc[i, "tx_hash"],
                                     "rejected" if row["Won't be repaid"] else "open")
                    changed += 1
            _flash(f"Removed {len(removed)} claim(s), updated {changed}.")

    paid = table[table["Status"] == "Paid"]
    if not paid.empty:
        with st.expander(f"Repaid claims ({len(paid)})"):
            st.dataframe(
                pd.DataFrame({
                    "Date": paid["Date"].dt.date, "Description": paid["Description"],
                    "Amount": paid["Amount"], "Paid on": paid["Paid on"].dt.date,
                    "Days to repay": paid["Days waiting"],
                }),
                hide_index=True, width="stretch",
                column_config={"Amount": st.column_config.NumberColumn(format="RM %.2f")},
            )


def _match(table, payments):
    st.markdown("#### Reimbursements received")
    if payments.empty:
        st.caption("No reimbursements found in your statements yet.")
        return
    open_claims = table[table["Status"] == "Unpaid"]
    waiting = payments[payments["Unmatched"] > 0.005].sort_values("Date", ascending=False)
    if open_claims.empty and not waiting.empty:
        st.info(
            f"{len(waiting)} reimbursement(s) totalling RM {waiting['Unmatched'].sum():,.2f} "
            "are not linked to claims. Mark the expenses they repaid below, then link them here."
        )
        st.dataframe(
            pd.DataFrame({"Date": waiting["Date"].dt.date, "Description": waiting["Description"],
                          "Not linked": waiting["Unmatched"]}),
            hide_index=True, width="stretch",
            column_config={"Not linked": st.column_config.NumberColumn(format="RM %.2f")},
        )
        waiting = waiting.iloc[0:0]
    for _, pay in waiting.iterrows():
        with st.container(border=True):
            st.markdown(
                f"**RM {pay['Amount']:,.2f}** received {pay['Date']:%d %b %Y} · {pay['Description']}"
            )
            if pay["Linked"] > 0:
                st.caption(f"RM {pay['Linked']:,.2f} already linked; RM {pay['Unmatched']:,.2f} left.")
            key = pay["tx_hash"]
            match = match_payment(open_claims, pay["Unmatched"], pay["Date"])
            if match:
                match, kind = match
                chosen = open_claims[open_claims["tx_hash"].isin(match)]
                if kind == "oldest":
                    st.markdown(f"Your {len(chosen)} oldest unpaid claim(s) add up exactly:")
                else:
                    st.markdown(
                        f"These {len(chosen)} unpaid claim(s) add up exactly. Other claims are "
                        "older, so check this is the right set before linking:"
                    )
                st.markdown("\n".join(f"- {_label(r)}" for _, r in chosen.iterrows()))
                if st.button("Link these claims", key=f"claims_link_{key}", type="primary"):
                    link_claims(match, key)
                    _flash(f"Linked {len(match)} claim(s) to the RM {pay['Amount']:,.2f} payment.")
            else:
                st.caption(
                    f"No set of unpaid claims from the {MATCH_WINDOW_DAYS} days before it adds "
                    "up exactly. Pick them yourself:"
                )
            eligible = open_claims[open_claims["Date"] <= pay["Date"]]
            if eligible.empty:
                continue
            options = eligible["tx_hash"].tolist()
            labels = dict(zip(options, (_label(r) for _, r in eligible.iterrows())))
            picked = st.multiselect(
                "Claims paid by this", options, format_func=labels.get,
                key=f"claims_pick_{key}",
            )
            if picked:
                total = float(eligible[eligible["tx_hash"].isin(picked)]["Amount"].sum())
                diff = pay["Unmatched"] - total
                note = "exact" if abs(diff) < 0.005 else f"RM {diff:,.2f} {'left' if diff > 0 else 'over'}"
                st.caption(f"Selected RM {total:,.2f} ({note})")
                if st.button("Link selected", key=f"claims_link_pick_{key}"):
                    link_claims(picked, key)
                    _flash(f"Linked {len(picked)} claim(s).")

    linked = payments[payments["Claims"] > 0].sort_values("Date", ascending=False)
    if not linked.empty:
        with st.expander(f"Linked reimbursements ({len(linked)})"):
            for _, pay in linked.iterrows():
                left, right = st.columns([4, 1])
                left.markdown(
                    f"{pay['Date']:%d %b %Y} · RM {pay['Amount']:,.2f} · "
                    f"{pay['Claims']} claim(s), RM {pay['Linked']:,.2f}"
                )
                if right.button("Unlink", key=f"claims_unlink_{pay['tx_hash']}"):
                    unlink_payment(pay["tx_hash"])
                    _flash("Unlinked; those claims are unpaid again.")


def _mark(clean_df, table):
    st.markdown("#### Mark expenses as claims")
    spending = clean_df[(clean_df["Amount"] < 0) & clean_df["Type"].isin(CLAIMABLE_TYPES)]
    if spending.empty:
        st.caption("No spending to mark yet.")
        return
    last = spending["Date"].max().date()
    earliest = spending["Date"].min().date()
    # The last 60 days, or everything when there is less history than that.
    first = max((spending["Date"].max() - pd.Timedelta(days=60)).date(), earliest)
    left, right = st.columns(2)
    period = left.date_input(
        "Dates", (first, last), min_value=earliest, max_value=last,
        key="claims_dates",
    )
    search = right.text_input("Search descriptions", key="claims_search")
    rows = spending
    if isinstance(period, (tuple, list)) and len(period) == 2:
        rows = rows[(rows["Date"].dt.date >= period[0]) & (rows["Date"].dt.date <= period[1])]
    if search:
        rows = rows[rows["Description"].str.contains(search, case=False, regex=False)]
    rows = rows.sort_values("Date", ascending=False).head(500).reset_index(drop=True)
    if rows.empty:
        st.caption("Nothing matches.")
        return
    claimed = set(table["tx_hash"])
    view = pd.DataFrame({
        "Claim": rows["tx_hash"].isin(claimed),
        "Date": rows["Date"].dt.date,
        "Amount": -rows["Amount"],
        "Description": rows["Description"],
        "Category": rows["Category"],
    })
    edited = st.data_editor(
        view, hide_index=True, width="stretch",
        disabled=["Date", "Description", "Category", "Amount"],
        column_config={"Amount": st.column_config.NumberColumn(format="RM %.2f")},
        key=f"claims_mark_{period}_{search}",
    )
    if st.button("Save claims", type="primary", key="claims_mark_save"):
        added = rows.loc[edited["Claim"] & ~view["Claim"], "tx_hash"].tolist()
        removed = rows.loc[~edited["Claim"] & view["Claim"], "tx_hash"].tolist()
        set_claimed(added, True)
        set_claimed(removed, False)
        _flash(f"Marked {len(added)} expense(s) as claims, unmarked {len(removed)}.")
