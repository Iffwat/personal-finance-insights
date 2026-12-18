"""Recurring Payments tab."""
import plotly.express as px
import streamlit as st

from ui.theme import DARK, PAL


def render(*, cached_recurring, clean_df, data_version):
    st.subheader("Recurring Payments & Subscriptions")
    st.caption(
        "Merchants you pay regularly (weekly to yearly) for a similar amount, "
        "detected from your full history; the sidebar filters do not apply. "
        "A price change compares the latest payment with the usual amount."
    )
    recurring = cached_recurring(data_version, clean_df)
    if recurring.empty:
        st.info("No recurring payments found yet. Import at least 3 months of statements.")
    else:
        r1, r2, r3 = st.columns(3)
        r1.metric("Recurring payments", len(recurring))
        r2.metric("Estimated monthly cost", f"RM {recurring['Monthly Cost'].sum():,.0f}")
        r3.metric("Estimated yearly cost", f"RM {recurring['Monthly Cost'].sum() * 12:,.0f}")

        changed = recurring[recurring["Fixed Price"] & (recurring["Price Change %"].abs() >= 1)]
        for _, row in changed.iterrows():
            direction = "up" if row["Price Change %"] > 0 else "down"
            st.warning(
                f"**{row['Merchant']}**: last payment RM {row['Last Amount']:,.2f} is "
                f"{direction} {abs(row['Price Change %']):.1f}% from the usual "
                f"RM {row['Typical Amount']:,.2f}."
            )

        st.dataframe(
            recurring,
            hide_index=True,
            use_container_width=True,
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
        fig_rec = px.bar(
            recurring.sort_values("Monthly Cost"),
            x="Monthly Cost", y="Merchant", orientation="h", color="Cadence",
            color_discrete_sequence=PAL, title="Monthly cost by recurring payment",
        )
        fig_rec.update_layout(**DARK, height=max(260, 40 * len(recurring) + 100),
                              xaxis_title="RM per month", yaxis_title="")
        st.plotly_chart(fig_rec, use_container_width=True)
