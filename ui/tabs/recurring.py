"""Recurring Payments tab."""
import plotly.express as px
import streamlit as st

from storage.database import load_hidden_recurring, set_hidden_recurring
from ui.common import metric_grid
from ui.theme import DARK, PAL


def render(*, cached_recurring, clean_df, data_version):
    st.caption(
        "Merchants you pay regularly (weekly to yearly) for a similar amount, "
        "detected from your full history; the sidebar filters do not apply. "
        "A price change compares the latest payment with the usual amount."
    )
    recurring = cached_recurring(data_version, clean_df)
    if recurring.empty:
        if load_hidden_recurring():
            st.info("Nothing left to show. You can restore removed rows below.")
        else:
            st.info("No recurring payments found yet. Import at least 3 months of statements.")
    else:
        monthly = recurring["Monthly Cost"].sum()
        metric_grid([
            ("Recurring payments", len(recurring)),
            ("Estimated monthly cost", f"RM {monthly:,.0f}"),
            ("Estimated yearly cost", f"RM {monthly * 12:,.0f}"),
        ])

        changed = recurring[recurring["Fixed Price"] & (recurring["Price Change %"].abs() >= 1)]
        for _, row in changed.iterrows():
            direction = "up" if row["Price Change %"] > 0 else "down"
            st.warning(
                f"**{row['Merchant']}**: last payment RM {row['Last Amount']:,.2f} is "
                f"{direction} {abs(row['Price Change %']):.1f}% from the usual "
                f"RM {row['Typical Amount']:,.2f}."
            )

        st.caption("Just a coincidence? Tick the box at the left of a row, then remove it.")
        # A new key after each removal or restore clears the old ticks, which
        # are row positions and would otherwise point at other merchants.
        table = st.dataframe(
            recurring,
            hide_index=True,
            width="stretch",
            on_select="rerun",
            selection_mode="multi-row",
            key=f"rec_table_{'|'.join(load_hidden_recurring())}",
            column_config={
                "Typical Amount": st.column_config.NumberColumn("Typical (RM)", format="%.2f"),
                "Last Amount": st.column_config.NumberColumn("Last (RM)", format="%.2f"),
                "Monthly Cost": st.column_config.NumberColumn("Per Month (RM)", format="%.2f"),
                "Price Change %": st.column_config.NumberColumn("Price Change", format="%.1f%%"),
                "First Date": st.column_config.DateColumn("First", format="DD/MM/YYYY"),
                "Last Date": st.column_config.DateColumn("Last", format="DD/MM/YYYY"),
                "Next Expected": st.column_config.DateColumn("Next Expected", format="DD/MM/YYYY"),
            },
        )
        picked = [recurring["Merchant"].iloc[i] for i in table.selection.rows if i < len(recurring)]
        st.button(
            f"Remove selected ({len(picked)})", key="rec_remove", disabled=not picked,
            on_click=_hide, args=(picked,),
        )
        fig_rec = px.bar(
            recurring.sort_values("Monthly Cost"),
            x="Monthly Cost", y="Merchant", orientation="h", color="Cadence",
            color_discrete_sequence=PAL, title="Monthly cost by recurring payment",
        )
        fig_rec.update_layout(**DARK, height=max(260, 40 * len(recurring) + 100),
                              xaxis_title="RM per month", yaxis_title="")
        st.plotly_chart(fig_rec, width="stretch")

    _removed_rows()


def _hide(merchants):
    set_hidden_recurring(load_hidden_recurring() + list(merchants))


def _restore():
    back = set(st.session_state.get("rec_restore", []))
    set_hidden_recurring([m for m in load_hidden_recurring() if m not in back])
    st.session_state["rec_restore"] = []


def _removed_rows():
    hidden = load_hidden_recurring()
    if not hidden:
        return
    with st.expander(f"Removed ({len(hidden)})"):
        st.caption("Left out of this page, the bills on Home and the PDF report. "
                   "Your transactions are not changed.")
        chosen = st.multiselect("Rows to bring back", hidden, key="rec_restore")
        st.button("Restore", key="rec_restore_btn", disabled=not chosen, on_click=_restore)
