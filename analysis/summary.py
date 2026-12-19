"""Headline figures derived from a (filtered) transactions frame.

Future / Tabung deposits and withdrawals are movements between the user's own
accounts: they are reported separately and excluded from income and expenses.
"""
import pandas as pd


def compute_summary(df: pd.DataFrame) -> dict:
    """Split transactions by type and compute the totals the dashboard shows."""
    # ── Derived aggregates from filtered data ─────────────────────────────────────
    # Future / Tabung deposits and withdrawals are movements between your own
    # accounts. They are shown separately and excluded from income and expenses.
    internal_df = df[df["Type"] == "Internal Transfer"].copy()
    savings_in_df = internal_df[
        (internal_df["Category"] == "Savings / Tabung") & (internal_df["Amount"] < 0)
    ].copy()
    Savings_Categories = ["Savings / Tabung", "Tabung Withdrawal"]
    tabung_df = internal_df[internal_df["Category"].isin(Savings_Categories)].copy()
    other_internal_df = internal_df[~internal_df["Category"].isin(Savings_Categories)].copy()
    savings_out_df = internal_df[
        (internal_df["Category"] == "Tabung Withdrawal") & (internal_df["Amount"] > 0)
    ].copy()
    income_df = df[df["Type"] == "Income"].copy()
    reimbursement_df = df[df["Type"] == "Reimbursement"].copy()
    expense_df = df[df["Type"] == "Expense"].copy()
    external_transfer_df = df[df["Type"] == "External Transfer"].copy()
    investment_df = df[df["Type"] == "Investment"].copy()
    refund_df = df[df["Type"] == "Refund"].copy()

    expense_df["Amount"] = expense_df["Amount"].abs()
    savings_in_df["Amount"] = savings_in_df["Amount"].abs()
    savings_out_df["Amount"] = savings_out_df["Amount"].abs()
    # Net invested: money coming back from an investment lowers it (may go negative).
    investment_df["Amount"] = -investment_df["Amount"]

    total_income = income_df["Amount"].sum()
    total_reimbursements = reimbursement_df["Amount"].sum()
    # Spending is net of money handed back (e.g. a fuel pre-authorisation).
    # Category figures stay gross; refunds are not income.
    total_refunds = refund_df["Amount"].sum()
    total_expenses = expense_df["Amount"].sum() - total_refunds
    total_external_transfer_in = external_transfer_df.loc[
        external_transfer_df["Amount"] > 0, "Amount"
    ].sum()
    total_external_transfer_out = external_transfer_df.loc[
        external_transfer_df["Amount"] < 0, "Amount"
    ].abs().sum()
    total_investments = investment_df["Amount"].sum()
    total_savings_in = savings_in_df["Amount"].sum()
    total_savings_out = savings_out_df["Amount"].sum()
    net_tabung_movement = total_savings_in - total_savings_out
    total_other_internal_in = other_internal_df.loc[
        other_internal_df["Amount"] > 0, "Amount"
    ].sum()
    total_other_internal_out = other_internal_df.loc[
        other_internal_df["Amount"] < 0, "Amount"
    ].abs().sum()
    net_other_internal_movement = total_other_internal_out - total_other_internal_in

    # Change in the main account includes Tabung movements; overall surplus across
    # owned accounts excludes them. Both figures are useful, but neither treats a
    # Tabung withdrawal as new income.
    net_system_surplus = (
        total_income + total_reimbursements + total_external_transfer_in
        - total_expenses - total_external_transfer_out - total_investments
    )
    net_flow = net_system_surplus
    net_remaining = (
        total_income + total_reimbursements + total_external_transfer_in
        + total_savings_out + total_other_internal_in
        - total_expenses - total_external_transfer_out - total_investments
        - total_savings_in - total_other_internal_out
    )
    # Savings rate includes investments as retained wealth, but excludes
    # movements between owned accounts. Reimbursements and third-party receipts
    # remain separate from earned income.
    savings_rate = (
        (total_income - total_expenses - total_external_transfer_out) / total_income * 100
        if total_income > 0 else 0.0
    )

    cat_summary = (
        expense_df.groupby("Category")["Amount"]
        .sum().reset_index()
        .sort_values("Amount", ascending=False)
    )
    top_cat = cat_summary.iloc[0]["Category"] if not cat_summary.empty else "N/A"
    top_cat_amt = cat_summary.iloc[0]["Amount"] if not cat_summary.empty else 0.0

    return {
        "internal_df": internal_df,
        "savings_in_df": savings_in_df,
        "Savings_Categories": Savings_Categories,
        "tabung_df": tabung_df,
        "other_internal_df": other_internal_df,
        "savings_out_df": savings_out_df,
        "income_df": income_df,
        "reimbursement_df": reimbursement_df,
        "expense_df": expense_df,
        "external_transfer_df": external_transfer_df,
        "investment_df": investment_df,
        "total_income": total_income,
        "total_reimbursements": total_reimbursements,
        "total_expenses": total_expenses,
        "total_refunds": total_refunds,
        "total_external_transfer_in": total_external_transfer_in,
        "total_external_transfer_out": total_external_transfer_out,
        "total_investments": total_investments,
        "total_savings_in": total_savings_in,
        "total_savings_out": total_savings_out,
        "net_tabung_movement": net_tabung_movement,
        "total_other_internal_in": total_other_internal_in,
        "total_other_internal_out": total_other_internal_out,
        "net_other_internal_movement": net_other_internal_movement,
        "net_system_surplus": net_system_surplus,
        "net_flow": net_flow,
        "net_remaining": net_remaining,
        "savings_rate": savings_rate,
        "cat_summary": cat_summary,
        "top_cat": top_cat,
        "top_cat_amt": top_cat_amt,
    }
