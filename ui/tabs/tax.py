"""Tax relief (LHDN) tab: tag spending to relief types and see the yearly total."""
import pandas as pd
import streamlit as st

from analysis.tax import load_reliefs, relief_summary, tax_candidates, tax_years
from storage.database import delete_tax_tags, load_claims, load_tax_tags, save_tax_tags

UNREVIEWED = "—"
NOT_CLAIMABLE = "Not claimable"
VIEWS = ("Needs review", "Tagged", "All spending")


def _flash(message):
    st.session_state["tax_notice"] = message


def render(*, clean_df):
    config, reliefs = load_reliefs()
    st.caption(
        "A checklist for e-Filing, not tax advice. Spending that may qualify is "
        "suggested from its description; only items you confirm are counted, capped "
        "at each limit. Keep the receipts: LHDN can ask for them for 7 years. "
        + config.get("source_note", "")
    )
    if notice := st.session_state.pop("tax_notice", None):
        st.success(notice)

    years = tax_years(clean_df)
    if not years:
        st.info("Import statements to see tax relief suggestions.")
        return
    year = st.selectbox("Year of assessment (calendar year of spending)", years, key="tax_year")
    if year != config.get("assessment_year"):
        st.caption(
            f"Limits shown are for YA {config.get('assessment_year')}; check LHDN for YA {year}."
        )

    tags = load_tax_tags()
    claims = load_claims()
    candidates = tax_candidates(clean_df, year, reliefs, tags, claims["tx_hash"])
    summary = relief_summary(candidates, reliefs)

    c1, c2, c3 = st.columns([2, 1, 1])
    c1.metric("Relief confirmed", f"RM {summary['Claimable'].sum():,.2f}",
              help="Confirmed spending, capped at each relief's limit.")
    c2.metric("To review", int(summary["Items to review"].sum()),
              help="Suggested items you haven't confirmed or rejected yet.")
    c3.metric("Missing receipts", int(summary["Receipts missing"].sum()),
              help="Confirmed items not marked as having a receipt.")
    if not claims.empty:
        st.caption("Expenses marked as work claims are left out: they are repaid to you.")

    active = summary[(summary["Confirmed"] > 0) | (summary["To review"] > 0)]
    if active.empty:
        st.info(f"No spending in {year} matched a relief yet. Tag items below.")
    else:
        st.dataframe(
            active.drop(columns=["id"]),
            hide_index=True,
            width="stretch",
            column_config={
                col: st.column_config.NumberColumn(col, format="RM %.2f")
                for col in ("Limit", "Confirmed", "Claimable", "Room left", "To review")
            },
        )
    with st.expander("All reliefs and what they cover"):
        for relief in reliefs.values():
            st.markdown(f"**{relief['name']}** (up to RM {relief['limit']:,.0f}): {relief['note']}")
        st.caption(
            "Reliefs that never show on a bank statement (individual RM9,000, EPF, SOCSO, "
            "spouse and child reliefs) are not listed. Edit analysis/tax_reliefs.json to "
            "change limits or keywords."
        )

    _review(candidates, reliefs, year)


def _review(candidates, reliefs, year):
    st.markdown("#### Review spending")
    names = {rid: r["name"] for rid, r in reliefs.items()}
    ids_by_name = {name: rid for rid, name in names.items()}
    left, right = st.columns([1, 2])
    view = left.radio("Show", VIEWS, horizontal=True, key="tax_view")
    search = right.text_input("Search descriptions", key="tax_search")

    rows = candidates
    if view == "Needs review":
        rows = rows[rows["Status"] == "Suggested"]
    elif view == "Tagged":
        rows = rows[rows["Status"].isin(["Confirmed", "Not claimable"])]
    if search:
        rows = rows[rows["Description"].str.contains(search, case=False, regex=False)]
    if view == "Needs review" and not rows.empty and st.toggle(
        "One at a time, with keyboard shortcuts", key="tax_quick",
        help="Y confirms, N marks not claimable, S skips.",
    ):
        _quick_review(rows, names, ids_by_name)
        _download(candidates, names, year)
        return
    if rows.empty:
        st.caption("Nothing to show here.")
        _download(candidates, names, year)
        return
    if len(rows) > 500:
        st.caption(f"Showing the 500 largest of {len(rows)} items; search to narrow it down.")
        rows = rows.nlargest(500, "Spent").sort_values("Date")

    def shown_relief(row):
        if row["Status"] == "Confirmed":
            return names[row["Relief"]]
        if row["Status"] == "Not claimable":
            return NOT_CLAIMABLE
        if row["Status"] == "Suggested":
            return names[row["Suggested"]]
        return UNREVIEWED

    # Editable columns first, so they stay visible in a narrow window.
    table = pd.DataFrame({
        "Relief": rows.apply(shown_relief, axis=1),
        "Receipt kept": rows["Receipt"].astype(bool),
        "Date": rows["Date"].dt.date,
        "Spent": rows["Spent"],
        "Description": rows["Description"],
        "Status": rows["Status"],
    }).reset_index(drop=True)
    hashes = rows["tx_hash"].tolist()

    edited = st.data_editor(
        table,
        hide_index=True,
        width="stretch",
        disabled=["Date", "Description", "Spent", "Status"],
        column_config={
            "Spent": st.column_config.NumberColumn("Spent", format="RM %.2f"),
            "Relief": st.column_config.SelectboxColumn(
                "Relief", options=[UNREVIEWED, NOT_CLAIMABLE, *names.values()], required=True
            ),
        },
        key=f"tax_editor_{year}_{view}_{search}",
    )

    b1, b2 = st.columns(2)
    if b1.button("Save changes", type="primary", key="tax_save"):
        save, remove = {}, []
        for i, row in edited.iterrows():
            before = table.iloc[i]
            if row["Relief"] == before["Relief"] and row["Receipt kept"] == before["Receipt kept"]:
                continue
            if row["Relief"] == UNREVIEWED:
                remove.append(hashes[i])
            else:
                relief_id = "" if row["Relief"] == NOT_CLAIMABLE else ids_by_name[row["Relief"]]
                save[hashes[i]] = (relief_id, bool(row["Receipt kept"]))
        if save:
            save_tax_tags(save)
        if remove:
            delete_tax_tags(remove)
        _flash(f"Saved {len(save) + len(remove)} change(s).")
        st.rerun()
    pending = edited[table["Status"] == "Suggested"]
    if not pending.empty and b2.button(
        f"Confirm all {len(pending)} suggestion(s) shown", key="tax_confirm_all"
    ):
        tags = {}
        for i, row in pending.iterrows():
            if row["Relief"] == UNREVIEWED:
                continue
            relief_id = "" if row["Relief"] == NOT_CLAIMABLE else ids_by_name[row["Relief"]]
            tags[hashes[i]] = (relief_id, bool(row["Receipt kept"]))
        save_tax_tags(tags)
        _flash(f"Confirmed {len(tags)} item(s).")
        st.rerun()
    _download(candidates, names, year)


def _quick_review(rows, names, ids_by_name):
    """Review suggestions one by one: Y confirm, N not claimable, S skip."""
    skipped = st.session_state.setdefault("tax_skipped", [])
    pending = rows[~rows["tx_hash"].isin(skipped)]
    if pending.empty:
        st.success(f"You've been through all {len(rows)} suggestion(s); {len(skipped)} skipped.")
        if skipped and st.button("Show skipped ones again", key="tax_quick_reset"):
            st.session_state["tax_skipped"] = []
            st.rerun()
        return
    row = pending.iloc[0]
    done = len(rows) - len(pending)
    st.progress(done / len(rows), text=f"{done + 1} of {len(rows)}")
    with st.container(border=True):
        st.markdown(f"**RM {row['Spent']:,.2f}** · {row['Date']:%d %b %Y}")
        st.markdown(row["Description"])
        options = list(names.values())
        relief_name = st.selectbox("Relief", options, index=options.index(names[row["Suggested"]]),
                                   key=f"tax_quick_relief_{row['tx_hash']}")
        receipt = st.checkbox("I kept the receipt", key=f"tax_quick_receipt_{row['tx_hash']}")
        b1, b2, b3 = st.columns(3)
        if b1.button("Confirm", type="primary", shortcut="Y", key="tax_quick_yes", width="stretch"):
            save_tax_tags({row["tx_hash"]: (ids_by_name[relief_name], receipt)})
            st.rerun()
        if b2.button("Not claimable", shortcut="N", key="tax_quick_no", width="stretch"):
            save_tax_tags({row["tx_hash"]: ("", False)})
            st.rerun()
        if b3.button("Skip", shortcut="S", key="tax_quick_skip", width="stretch"):
            skipped.append(row["tx_hash"])
            st.rerun()


def _download(candidates, names, year):
    confirmed = candidates[candidates["Status"] == "Confirmed"]
    if confirmed.empty:
        return
    export = pd.DataFrame({
        "Date": confirmed["Date"].dt.strftime("%d/%m/%Y"),
        "Relief": confirmed["Relief"].map(names),
        "Description": confirmed["Description"],
        "Amount (RM)": confirmed["Spent"].round(2),
        "Receipt kept": confirmed["Receipt"].map({True: "Yes", False: "No"}),
    }).sort_values(["Relief", "Date"])
    st.download_button(
        "Download confirmed items (CSV)",
        export.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"tax-relief-{year}.csv",
        mime="text/csv",
        key="tax_download",
    )
