# 💹 Personal Finance Insights (Bank Statement Analyzer)

A powerful, interactive web application built with **Streamlit** to automatically parse, analyze, and visualize your financial transactions directly from PDF bank statements.

---

## ✨ Features

- **Statement import**: **Maybank** PDFs (auto-detected, including password-protected files), a generic PDF table reader, and **CSV / Excel / OFX / QFX** exports from banks and e-wallets. Duplicate rows across statements are skipped and running balances are reconciled on import.
- **Categorization you control**: editable default rules (`analysis/default_rules.json`), your own rules, per-transaction overrides (which you can copy to the same merchant's other transactions after a preview), and a queue of uncategorised merchants ranked by spend with suggestions from your own history.
- **Income**: average, typical and 12-month income, a health check (emergency fund, share of income kept, fixed commitments, trend, stability, reliance on one payer) with a suggested next step, income by source month by month, where each RM 100 goes, payday and salary changes, and a bonus or raise planner. General rules of thumb, not financial advice.
- **Expenses**: any month's spending against your usual, split into commitments, essentials and lifestyle, with notes on what rose, small purchases and uncategorised spending, category and merchant breakdowns and a what-if-you-cut-back calculator.
- **Savings**: Tabung balance (with an opening balance you can set), amount saved each month, savings rate and streak, adviser-style notes, emergency fund and goal progress, and a what-it-could-grow-to projection.
- **Investments**: record your holdings and see their worth, gain and spread; money invested each month from your statements; readiness notes (emergency fund first, regular investing, concentration and risk); a market-fall test and a projection. It recommends no products.
- **KWSP**: upload your member statement (Penyata Ahli) to see account balances, monthly contributions and missing months; it also estimates contributions from a salary and projects the balance at 60. Only dates and amounts are stored.
- **Cost of Living**: fuel, toll, parking, transport, bills, groceries and more for any month, compared with your other months, with a month-by-month chart and the transactions behind each figure. Refunds are netted off and work claims are left out.
- **Insights**: recurring payments and price changes (remove rows that only repeat by coincidence, and restore them later), unusual transactions and category spikes, a month-end forecast, cash runway, budgets with month-end projections, and savings goals linked to Future/Tabung.
- **Tax relief (LHDN)**: spending that may qualify for Malaysian income tax reliefs (lifestyle, sports, medical, education, SSPN, PRS, insurance, EV charging, childcare and more) is suggested from its description. You confirm each item and note whether you kept the receipt; confirmed spending is totalled per relief, capped at its limit, and can be downloaded as CSV for e-Filing. Limits and keywords live in `analysis/tax_reliefs.json` (YA 2026 values). This is a checklist, not tax advice: check LHDN's current rules before filing.
- **Zakat (Selangor)**: estimates zakat on income, savings, investments (including ASB/ASNB) and gold, plus fitrah, and compares it with zakat payments in your statements. Nisab, gold prices and the Lembaga Zakat Selangor source pages are in `analysis/zakat_rates.json`. An estimate, not a ruling.
- **Work claims**: mark expenses your employer will repay, then link each reimbursement to the claims it paid. The app suggests the set of unpaid claims that adds up exactly, and shows what you are still owed and how long it has been waiting. Claimed expenses are left out of the tax relief totals.
- **Exports**: CSV/Excel of transactions and a monthly **PDF report**.
- **Pages, not tabs**: a menu on the left groups the pages into Start, Dashboard, Planning, Tax & claims and Data. **Home** sums up the latest month (money in, money out, projected month end) and shows what needs attention: budgets over or at risk, bills due in the next 14 days, claims still owed, tax items to review and goal progress, each with a link to its page.
- **Filters where they apply**: date, category, type, keyword and amount filters appear in the menu only on Overview, Cash Flow, Weekly, Budgets and Review, and keep their values when you move between pages. A badge on every page says whether it uses the filters or all your data.
- **Clickable charts and steady colours**: click a bar in Overview's *Expenses by Category* chart to list its transactions (double-click the chart to clear). Each category keeps the same colour in every chart.
- **Keyboard shortcuts**: in Tax Relief, turn on *One at a time, with keyboard shortcuts* to go through suggestions with **Y** (confirm), **N** (not claimable) and **S** (skip). In Review & Edit, **Ctrl+Enter** adds the rule.
- **Bahasa Melayu**: pick the language at the bottom of the menu. The menu, filters, Home and shared notices are translated; the other pages are still in English.
- **Tidier descriptions**: when a transaction runs over a page break, PDF statements glue the page footer and the next page's header into its description. That text is removed when the data is shown, so the transaction is categorised and matched by its real description. Stored data is not changed.
- **Interactive Dashboards**: Deep dive into your spending and income trends with rich, dynamic charts powered by **Plotly**.
- **Financial KPIs**: Quickly understand your financial health at a glance with top-level key performance indicators (Total Income, Total Expenses, Net Savings, etc.).
- **Local SQLite Storage**: Your data stays yours. Parsed transactions are stored locally in an SQLite database, allowing you to build historical trends across multiple statements without cloud privacy concerns. Backup, restore and delete-all are on the **Manage data** page.
- **Light or dark**: choose Light, Dark or System from Streamlit's ⋮ menu at the top right. Cards and charts follow the choice.
- **Colourful design**: each menu section has its own colours, used in the page banner, metric tiles, headings and menu highlight. Base colours for light and dark mode are in `.streamlit/config.toml`; the styling is in `ui/theme.py`.

## 🛠️ Tech Stack

- **Frontend / Framework:** [Streamlit](https://streamlit.io/)
- **Data Manipulation:** [Pandas](https://pandas.pydata.org/), NumPy
- **Visualization:** [Plotly Express & Graph Objects](https://plotly.com/python/)
- **PDF Extraction:** [pdfplumber](https://github.com/jsvine/pdfplumber)
- **Reports:** [fpdf2](https://py-pdf.github.io/fpdf2/), Excel via openpyxl
- **Database:** SQLite3

## 🚀 Getting Started

### Prerequisites
Make sure you have Python 3.8+ installed on your machine.

### Quick start on Windows

Double-click **`run.bat`**. The first run creates a private Python environment in `.venv` and installs the requirements (a few minutes); later runs start the app straight away at `http://localhost:8501`.

### Docker

```bash
docker build -t finance-insights .
docker run -p 8501:8501 -v "$(pwd)/data:/app/data" finance-insights
```

The database stays in your local `data/` folder, outside the image.

### Manual installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/Iffwat/personal-finance-insights.git
   cd personal-finance-insights
   ```

2. **Create a virtual environment (optional but recommended)**
   ```bash
   python -m venv venv
   # On Windows
   venv\Scripts\activate
   # On macOS/Linux
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

### Running the App

Start the Streamlit server with the following command:
```bash
streamlit run app.py
```
The application will open automatically in your default web browser (usually at `http://localhost:8501`).

## 📖 Usage

1. **Import Statements**: Open the **Import** page (under Data), leave the format on **Auto-detect** (or pick one), and upload PDF, CSV, Excel or OFX statements. Enter your name(s) as printed on the statement on **Manage data → Settings** so transfers between your own accounts are not counted as spending.
2. **Review Data**: The app will extract your transactions and securely store them in the local database.
3. **Analyze**: Start on **Home**, then open any page from the menu on the left.

## 🔒 Privacy & Security
This application runs entirely locally. Your bank statements and financial data are never transmitted over the internet or sent to external servers; category suggestions are worked out from your own history on your computer. Data is kept in the git-ignored `data/` directory. Restore and delete-all first save a copy of your previous data to `data/backups/`. PDF passwords are only used to open the file during import and are never stored.

The database file itself is not encrypted: anyone with access to your user account can read `data/finance.sqlite3`. Use your operating system's disk encryption (e.g. BitLocker) to protect it at rest.

## 🤝 Contributing
Contributions, issues, and feature requests are welcome! Feel free to check the issues page.

---
*Built to make personal finance tracking a little less tedious and a lot more insightful.*


## Accounting model

The analyzer separates transaction direction from the financial meaning of a transaction:

- **Income**: salary and other earned income.
- **Reimbursements**: claim repayments are shown separately and are not treated as salary.
- **Actual expenses**: purchases, bills and merchant payments.
- **Refunds**: pre-authorisation refunds (e.g. fuel pumps) are a separate type. They are not income; total spending and Cost of Living are net of them, while per-category figures elsewhere are before refunds.
- **Internal transfers**: movements between accounts owned by the user. Transfers labelled `FUND Future` / `WTDRW Future` are recognised as deposits to and withdrawals from the Future (Tabung) holding account. These are excluded from income and expenses.
- **Other own-account allocations**: own-name transfers with memos such as Toll, Insurance or Game are shown separately from purchases.
- **Investments**: ASB/ASNB allocations are tracked separately from living expenses.
- **External transfers**: unidentified person-to-person transfers are shown separately until the user can verify their purpose.

The Cash Flow Map reconciles both the main-account movement and the overall surplus across owned accounts. Monthly and weekly views show net Future/Tabung movement (deposits less withdrawals), rather than treating every deposit as permanent savings. Historical transactions are reclassified with the current rules when loaded, so an existing local database does not need to be deleted or re-imported.

Classification is rule-based. Unidentified transfers and ambiguous merchants should be reviewed before relying on category totals.
