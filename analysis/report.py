"""Monthly PDF report built with fpdf2 (pure Python, no external services)."""
import calendar

import pandas as pd
from fpdf import FPDF

from analysis.budgets import month_status
from analysis.insights import unusual_transactions
from analysis.recurring import detect_recurring
from analysis.summary import compute_summary

ACCENT = (119, 93, 208)
GREY = (110, 120, 135)
RED = (220, 60, 80)
GREEN = (0, 160, 110)


def _latin1(text):
    """Core PDF fonts only cover Latin-1; replace anything else."""
    return str(text).encode("latin-1", "replace").decode("latin-1")


def _rm(value):
    return f"RM {value:,.2f}"


class _Report(FPDF):
    def __init__(self, title):
        super().__init__(format="A4")
        self.title_text = title
        self.set_auto_page_break(auto=True, margin=15)
        self.set_margins(15, 15, 15)

    def header(self):
        self.set_font("Helvetica", "B", 16)
        self.set_text_color(*ACCENT)
        self.cell(0, 9, _latin1(self.title_text), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*ACCENT)
        self.line(15, self.get_y(), 195, self.get_y())
        self.ln(4)
        self.set_text_color(0, 0, 0)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*GREY)
        self.cell(0, 6, f"Personal Finance Insights - page {self.page_no()}", align="C")

    def section(self, title):
        self.ln(3)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(*ACCENT)
        self.cell(0, 7, _latin1(title), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)

    def note(self, text):
        self.set_font("Helvetica", "I", 9)
        self.set_text_color(*GREY)
        self.multi_cell(0, 5, _latin1(text), new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)

    def table(self, headers, rows, widths, aligns=None):
        aligns = aligns or ["L"] * len(headers)
        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(235, 232, 248)
        for header, width, align in zip(headers, widths, aligns):
            self.cell(width, 7, _latin1(header), border=0, align=align, fill=True)
        self.ln()
        self.set_font("Helvetica", "", 9)
        for i, row in enumerate(rows):
            fill = i % 2 == 1
            self.set_fill_color(248, 248, 252)
            for value, width, align in zip(row, widths, aligns):
                text = _latin1(value)
                while self.get_string_width(text) > width - 2 and len(text) > 3:
                    text = text[:-4] + "..."
                self.cell(width, 6, text, border=0, align=align, fill=fill)
            self.ln()

    def bars(self, items, width=120, label_width=55):
        """Simple horizontal bar chart: items is [(label, value)]."""
        if not items:
            return
        top = max(v for _, v in items) or 1
        self.set_font("Helvetica", "", 9)
        for label, value in items:
            y = self.get_y()
            text = _latin1(label)
            while self.get_string_width(text) > label_width - 2 and len(text) > 3:
                text = text[:-4] + "..."
            self.cell(label_width, 6, text)
            self.set_fill_color(*ACCENT)
            self.rect(15 + label_width, y + 1, max(width * value / top, 0.5), 4, style="F")
            self.set_x(15 + label_width + width + 2)
            self.cell(0, 6, _rm(value), new_x="LMARGIN", new_y="NEXT")


def build_monthly_report(clean_df, year, month, budgets=None, hidden_recurring=()):
    """Return the PDF bytes of a one-month summary report.

    ``clean_df`` is the processed transaction frame (all history, so trends
    and recurring payments have context); the totals cover only the month.
    """
    budgets = budgets or {}
    data = clean_df.dropna(subset=["Date"])
    month_df = data[(data["Date"].dt.year == year) & (data["Date"].dt.month == month)]
    label = f"{calendar.month_name[month]} {year}"
    pdf = _Report(f"Monthly Report - {label}")
    pdf.add_page()

    if month_df.empty:
        pdf.note("No transactions were imported for this month.")
        return bytes(pdf.output())

    summary = compute_summary(month_df)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*GREY)
    pdf.cell(0, 5, _latin1(
        f"{len(month_df)} transactions from {month_df['Date'].min():%d %b} "
        f"to {month_df['Date'].max():%d %b %Y}. Own-account moves (Future/Tabung) are "
        "excluded from income and spending."
    ), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    # Key figures
    pdf.section("Key figures")
    figures = [
        ("Income", summary["total_income"]),
        ("Reimbursements", summary["total_reimbursements"]),
        ("Spending", summary["total_expenses"]),
        ("Transfers to others", summary["total_external_transfer_out"]),
        ("Investments", summary["total_investments"]),
        ("Net into Future/Tabung (negative = withdrawn)", summary["net_tabung_movement"]),
        ("Overall surplus", summary["net_system_surplus"]),
    ]
    pdf.table(["", "Amount"], [(name, _rm(value)) for name, value in figures], [100, 45], ["L", "R"])
    surplus = summary["net_system_surplus"]
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*(GREEN if surplus >= 0 else RED))
    pdf.cell(0, 7, _latin1(
        f"{'Surplus' if surplus >= 0 else 'Deficit'} of {_rm(abs(surplus))}; "
        f"savings rate {summary['savings_rate']:.1f}% of income."
    ), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    # Spending by category
    cats = summary["cat_summary"]
    if not cats.empty:
        pdf.section("Spending by category")
        pdf.bars([(row["Category"], float(row["Amount"])) for _, row in cats.head(10).iterrows()])

    # Compared with the previous months
    previous = data[data["Date"] < pd.Timestamp(year, month, 1)]
    if not previous.empty:
        prev_months = previous["Date"].dt.to_period("M").nunique()
        prev_exp = previous[previous["Type"] == "Expense"].copy()
        prev_exp["Amount"] = prev_exp["Amount"].abs()
        avg = prev_exp.groupby("Category")["Amount"].sum() / max(prev_months, 1)
        rows = []
        for _, row in cats.head(10).iterrows():
            usual = float(avg.get(row["Category"], 0.0))
            change = row["Amount"] - usual
            rows.append((row["Category"], _rm(row["Amount"]), _rm(usual),
                         f"{'+' if change >= 0 else '-'}{_rm(abs(change))}"))
        pdf.section(f"Compared with your average month (previous {prev_months})")
        pdf.table(["Category", "This month", "Average", "Difference"], rows,
                  [70, 35, 35, 40], ["L", "R", "R", "R"])

    # Budgets
    if any(v > 0 for v in budgets.values()):
        expenses = month_df[month_df["Type"] == "Expense"].copy()
        expenses["Amount"] = expenses["Amount"].abs()
        status = month_status(expenses, budgets, year, month)
        status = status[status["Target"] > 0]
        if not status.empty:
            pdf.section("Budgets")
            pdf.table(
                ["Category", "Target", "Spent", "Used", "Status"],
                [(r["Category"], _rm(r["Target"]), _rm(r["Spent"]),
                  f"{r['% Used']:.0f}%", r["Status"]) for _, r in status.iterrows()],
                [60, 30, 30, 20, 40], ["L", "R", "R", "R", "L"],
            )

    # Recurring payments
    recurring = detect_recurring(data[data["Date"] <= month_df["Date"].max()],
                                 exclude=hidden_recurring)
    if not recurring.empty:
        pdf.section("Recurring payments")
        pdf.table(
            ["Merchant", "Cadence", "Usual", "Per month"],
            [(r["Merchant"], r["Cadence"], _rm(r["Typical Amount"]), _rm(r["Monthly Cost"]))
             for _, r in recurring.head(12).iterrows()],
            [80, 30, 35, 35], ["L", "L", "R", "R"],
        )

    # Unusual transactions this month
    unusual = unusual_transactions(data)
    unusual = unusual[(unusual["Date"].dt.year == year) & (unusual["Date"].dt.month == month)]
    if not unusual.empty:
        pdf.section("Unusual transactions")
        pdf.table(
            ["Date", "Description", "Amount", "x Usual"],
            [(f"{r['Date']:%d %b}", r["Description"], _rm(r["Amount"]), f"{r['Times Usual']:.1f}x")
             for _, r in unusual.head(10).iterrows()],
            [20, 110, 30, 20], ["L", "L", "R", "R"],
        )

    # Largest transactions
    spending = month_df[month_df["Type"] == "Expense"].sort_values("Amount").head(10)
    if not spending.empty:
        pdf.section("Largest purchases")
        pdf.table(
            ["Date", "Description", "Category", "Amount"],
            [(f"{r['Date']:%d %b}", r["Description"], r["Category"], _rm(-r["Amount"]))
             for _, r in spending.iterrows()],
            [20, 95, 40, 25], ["L", "L", "L", "R"],
        )

    return bytes(pdf.output())
