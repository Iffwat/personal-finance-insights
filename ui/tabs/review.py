"""Review & Edit tab."""
import pandas as pd
import streamlit as st

from analysis.merchants import suggest_categories, uncategorized_merchants
from analysis.processor import TRANSACTION_TYPES, known_categories, matches_keyword
from analysis.similar import similar_to_edits
from storage.database import add_custom_rule, delete_override, get_owner_names, replace_custom_rules, save_override


def render(*, clean_df, custom_rules, df):
    st.caption(
        "Change a transaction's category or type and click Save. Your edits "
        "override the automatic rules and are kept even if you delete and "
        "re-import the statement. Untick **Edited** to go back to the automatic "
        "category. Sidebar filters apply here too."
    )
    only_other = st.checkbox("Show only uncategorised (Other)", value=False)
    review_df = df if not only_other else df[df["Category"] == "Other"]
    review_df = review_df[
        ["tx_hash", "Date", "Description", "Amount", "Category", "Type", "Overridden"]
    ].reset_index(drop=True)

    if review_df.empty:
        st.info("No transactions match the current filters.")
    else:
        edited = st.data_editor(
            review_df,
            key="review_editor",
            hide_index=True,
            width="stretch",
            disabled=["Date", "Description", "Amount"],
            column_config={
                "tx_hash": None,  # hidden
                "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
                "Amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
                "Category": st.column_config.SelectboxColumn(
                    "Category",
                    options=known_categories(clean_df["Category"].unique()),
                    required=True,
                ),
                "Type": st.column_config.SelectboxColumn(
                    "Type",
                    options=sorted(set(TRANSACTION_TYPES) | set(clean_df["Type"].unique())),
                    required=True,
                ),
                "Overridden": st.column_config.CheckboxColumn(
                    "Edited", help="Untick to remove your manual override."
                ),
            },
        )
        if st.button("Save changes", type="primary"):
            changed = 0
            for before, after in zip(review_df.itertuples(), edited.itertuples()):
                if not before.tx_hash:
                    continue
                if before.Overridden and not after.Overridden:
                    delete_override(before.tx_hash)
                    changed += 1
                elif (after.Category, after.Type) != (before.Category, before.Type):
                    save_override(before.tx_hash, after.Category, after.Type)
                    changed += 1
            if changed:
                st.success(f"Saved {changed} change(s).")
                st.rerun()
            else:
                st.info("No changes to save.")

    _similar_section(clean_df)

    # ── Uncategorised merchants queue ────────────────────────────────────────
    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
    st.subheader("Uncategorised Merchants")
    st.caption(
        "Spending still in **Other**, grouped by merchant and ranked by total. "
        "Create a rule for the biggest ones first: the rule applies to all past "
        "and future transactions that contain the keyword."
    )
    queue = uncategorized_merchants(clean_df)
    if queue.empty:
        st.success("Nothing left in Other. Nice.")
    else:
        top = queue.head(30).copy()
        suggestions = suggest_categories(clean_df, top["Merchant"].tolist())
        top["Suggested"] = top["Merchant"].map(lambda m: suggestions.get(m, ("",))[0])
        q1, q2 = st.columns([3, 2])
        with q1:
            st.dataframe(
                top[["Merchant", "Transactions", "Total", "Suggested", "Example"]],
                hide_index=True,
                width="stretch",
                column_config={
                    "Total": st.column_config.NumberColumn("Total (RM)", format="%.2f"),
                    "Suggested": st.column_config.TextColumn(
                        "Suggested",
                        help="From merchants with the same brand you already categorised. Worked out on this computer only.",
                    ),
                },
            )
        with q2:
            pick = st.selectbox(
                "Merchant", queue["Merchant"].head(30).tolist(), key="rule_merchant"
            )
            keyword = st.text_input(
                "Keyword to match",
                value=str(pick).lower(),
                key=f"rule_kw_{pick}",
                help=(
                    "Matched as a whole word, case-insensitive. Shorten it to "
                    "cover more branches (e.g. 'springhill'). Start with 're:' "
                    "for a regular expression."
                ),
            )
            category_options = known_categories(clean_df["Category"].unique())
            suggested = suggestions.get(pick)
            rule_cat = st.selectbox(
                "Category", category_options,
                index=category_options.index(suggested[0]) if suggested and suggested[0] in category_options else 0,
                key=f"rule_cat_{pick}",
            )
            if suggested:
                st.caption(f"Suggested because **{suggested[1]}** is {suggested[0]}.")
            rule_type = st.selectbox(
                "Type", ["(automatic)"] + TRANSACTION_TYPES, key="rule_type",
                help="Automatic uses Income for money in and Expense for money out.",
            )
            if keyword.strip():
                hits = clean_df["Description"].map(
                    lambda d: matches_keyword(str(d).lower(), keyword.strip())
                )
                # Own-account transfers are settled before user rules, so the
                # rule will not touch them.
                applies = hits & (clean_df["Type"] != "Internal Transfer")
                now_other = applies & (clean_df["Category"] == "Other")
                skipped = int((hits & ~applies).sum())
                st.caption(
                    f"Will categorise **{int(applies.sum())}** transaction(s): "
                    f"{int(now_other.sum())} currently Other, "
                    f"{int(applies.sum() - now_other.sum())} from other categories."
                    + (f" {skipped} own-account transfer(s) also contain it and stay as they are."
                       if skipped else "")
                )
            if st.button("Add rule", type="primary", disabled=not keyword.strip(),
                         shortcut="Ctrl+Enter", help="Shortcut: Ctrl+Enter"):
                add_custom_rule(
                    keyword.strip(), rule_cat,
                    None if rule_type == "(automatic)" else rule_type,
                )
                st.success(f"Rule added: '{keyword.strip()}' -> {rule_cat}")
                st.rerun()

    # ── My rules editor ──────────────────────────────────────────────────────
    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
    st.subheader("My Rules")
    st.caption(
        "Your rules are checked before the built-in merchant rules, top to "
        "bottom; the first match wins. Transfers between your own accounts are "
        "recognised first and are not affected. Add, edit or delete rows, then "
        "Save. Manual edits in the table above take priority over any rule."
    )
    rules_df = pd.DataFrame(
        [
            {
                "Keyword": r["keywords"][0],
                "Category": r["category"],
                "Type": r["type_override"] or "(automatic)",
            }
            for r in custom_rules
        ],
        columns=["Keyword", "Category", "Type"],
    )
    edited_rules = st.data_editor(
        rules_df,
        key="rules_editor",
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        column_config={
            "Keyword": st.column_config.TextColumn("Keyword", required=True),
            "Category": st.column_config.SelectboxColumn(
                "Category",
                options=known_categories(clean_df["Category"].unique()),
                required=True,
            ),
            "Type": st.column_config.SelectboxColumn(
                "Type", options=["(automatic)"] + TRANSACTION_TYPES,
                default="(automatic)",
            ),
        },
    )
    if st.button("Save rules"):
        kept = replace_custom_rules(
            (
                row["Keyword"],
                row["Category"],
                None if row["Type"] in (None, "(automatic)") or pd.isna(row["Type"]) else row["Type"],
            )
            for _, row in edited_rules.iterrows()
        )
        st.success(f"Saved {kept} rule(s).")
        st.rerun()


def _similar_section(clean_df):
    """Offer to copy manual edits to the same merchant's other transactions."""
    rows = similar_to_edits(clean_df, get_owner_names())
    if rows.empty:
        return
    st.markdown('<div class="fancy-divider"></div>', unsafe_allow_html=True)
    st.subheader("Apply my edits to similar transactions")
    st.caption(
        f"**{len(rows)}** transaction(s) share a merchant or person, and direction, "
        "with one you edited. Untick any that are for something else, then apply. "
        "Rows are pre-ticked only if none from that merchant has a specific category yet. "
        "Come back after importing a new statement. Uses all your data."
    )
    edited = st.data_editor(
        rows,
        # A new key whenever the rows change, so old ticks cannot land on new rows.
        key=f"similar_{hash(tuple(rows['tx_hash']))}",
        hide_index=True,
        width="stretch",
        disabled=[c for c in rows.columns if c != "Apply"],
        column_config={
            "tx_hash": None,
            "New Type": None,
            "Date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
            "Amount": st.column_config.NumberColumn("Amount (RM)", format="%.2f"),
        },
    )
    chosen = edited[edited["Apply"]]
    if st.button(f"Apply to {len(chosen)} ticked", type="primary", disabled=chosen.empty):
        for row in chosen.to_dict("records"):
            save_override(row["tx_hash"], row["New Category"], row["New Type"])
        st.rerun()
