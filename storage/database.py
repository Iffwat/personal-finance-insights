"""Local SQLite persistence for Personal Finance Insights.

The database lives under the ignored data/ directory. Only application code is
committed; bank statements and transaction records remain local to the user.
"""
from collections import Counter, namedtuple
from pathlib import Path
import hashlib
import re
import sqlite3
from contextlib import contextmanager

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
DB_PATH = DATA_DIR / "finance.sqlite3"

SaveResult = namedtuple("SaveResult", ["saved", "duplicates"])


def _fingerprint_base(date_value, description, amount):
    """Normalized identity of one transaction, independent of the file name.

    The running balance is deliberately excluded so rows imported before the
    parser stored balances still match rows imported afterwards.
    """
    date_text = "" if date_value is None else str(date_value).strip()
    desc_text = re.sub(r"\s+", " ", str(description or "")).strip().lower()
    return f"{date_text}|{desc_text}|{float(amount or 0):.2f}"


def compute_fingerprints(records):
    """Return a hash per (date, description, amount) record, in order.

    Identical rows inside one statement (e.g. two equal coffees on the same
    day) get an occurrence number so they stay distinct, while the same rows in
    an overlapping statement produce the same hashes and are detected.
    """
    seen = Counter()
    hashes = []
    for date_value, description, amount in records:
        base = _fingerprint_base(date_value, description, amount)
        occurrence = seen[base]
        seen[base] += 1
        hashes.append(
            hashlib.sha256(f"{base}#{occurrence}".encode("utf-8")).hexdigest()
        )
    return hashes


@contextmanager
def _connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db():
    """Create the local database schema when the application first starts."""
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS statements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL UNIQUE,
                month INTEGER NOT NULL,
                year INTEGER NOT NULL,
                imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                statement_id INTEGER NOT NULL,
                transaction_date TEXT,
                description TEXT NOT NULL DEFAULT '',
                amount REAL NOT NULL DEFAULT 0,
                balance REAL,
                category TEXT NOT NULL DEFAULT 'Other',
                type TEXT NOT NULL DEFAULT 'Expense',
                tx_hash TEXT,
                FOREIGN KEY (statement_id) REFERENCES statements(id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_transactions_statement
                ON transactions(statement_id);
            CREATE INDEX IF NOT EXISTS idx_transactions_date
                ON transactions(transaction_date);

            CREATE TABLE IF NOT EXISTS budgets (
                category TEXT PRIMARY KEY,
                amount REAL NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS category_overrides (
                tx_hash TEXT PRIMARY KEY,
                category TEXT,
                type TEXT,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS custom_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                category TEXT NOT NULL,
                type TEXT,
                position INTEGER NOT NULL DEFAULT 0
            );
            """
        )
        _migrate(conn)


def _migrate(conn):
    """Bring databases created by older versions up to the current schema."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(transactions)")}
    if "tx_hash" not in columns:
        conn.execute("ALTER TABLE transactions ADD COLUMN tx_hash TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_transactions_hash ON transactions(tx_hash)"
    )

    # Backfill fingerprints for rows saved before tx_hash existed, one
    # statement at a time so occurrence numbers match a fresh import.
    pending = conn.execute(
        "SELECT DISTINCT statement_id FROM transactions WHERE tx_hash IS NULL"
    ).fetchall()
    for (statement_id,) in pending:
        rows = conn.execute(
            """
            SELECT id, transaction_date, description, amount
            FROM transactions WHERE statement_id = ? ORDER BY id
            """,
            (statement_id,),
        ).fetchall()
        hashes = compute_fingerprints(
            (r["transaction_date"], r["description"], r["amount"]) for r in rows
        )
        conn.executemany(
            "UPDATE transactions SET tx_hash = ? WHERE id = ?",
            [(h, r["id"]) for h, r in zip(hashes, rows)],
        )


def statement_exists(filename):
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM statements WHERE filename = ? LIMIT 1",
            (str(filename),),
        ).fetchone()
    return row is not None


def save_transactions(df, filename, month, year):
    """Save parsed statement rows.

    Rows already stored under a *different* statement (same date, description
    and amount) are skipped, so a renamed or overlapping statement is not
    double-counted. Returns ``SaveResult(saved, duplicates)``.
    """
    if df is None or df.empty:
        return SaveResult(0, 0)

    required = {"Date", "Description", "Amount"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(
            "Transaction data is missing required columns: "
            + ", ".join(sorted(missing))
        )

    init_db()
    rows = []
    for _, row in df.iterrows():
        date_value = row.get("Date")
        if pd.isna(date_value):
            date_value = None
        else:
            date_value = str(date_value)

        amount_value = pd.to_numeric(row.get("Amount"), errors="coerce")
        if pd.isna(amount_value):
            amount_value = 0.0

        balance_value = pd.to_numeric(row.get("Balance"), errors="coerce")
        if pd.isna(balance_value):
            balance_value = None

        rows.append((
            date_value,
            str(row.get("Description", "") or ""),
            float(amount_value),
            None if balance_value is None else float(balance_value),
            str(row.get("Category", "Other") or "Other"),
            str(row.get("Type", "Expense") or "Expense"),
        ))

    hashes = compute_fingerprints((r[0], r[1], r[2]) for r in rows)

    with _connect() as conn:
        existing = {
            row["tx_hash"]
            for row in conn.execute(
                """
                SELECT t.tx_hash FROM transactions AS t
                INNER JOIN statements AS s ON s.id = t.statement_id
                WHERE s.filename <> ? AND t.tx_hash IS NOT NULL
                """,
                (str(filename),),
            )
        }
        new_rows = [
            (*row, tx_hash)
            for row, tx_hash in zip(rows, hashes)
            if tx_hash not in existing
        ]
        duplicates = len(rows) - len(new_rows)
        if not new_rows:
            # Nothing new: do not create an empty statement entry.
            return SaveResult(0, duplicates)

        conn.execute(
            """
            INSERT INTO statements (filename, month, year)
            VALUES (?, ?, ?)
            ON CONFLICT(filename) DO UPDATE SET
                month = excluded.month,
                year = excluded.year
            """,
            (str(filename), int(month), int(year)),
        )
        statement = conn.execute(
            "SELECT id FROM statements WHERE filename = ?",
            (str(filename),),
        ).fetchone()
        statement_id = int(statement["id"])
        # Re-importing a statement replaces its transactions rather than
        # duplicating rows.
        conn.execute(
            "DELETE FROM transactions WHERE statement_id = ?",
            (statement_id,),
        )
        conn.executemany(
            """
            INSERT INTO transactions (
                statement_id, transaction_date, description, amount,
                balance, category, type, tx_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [(statement_id, *row) for row in new_rows],
        )

    return SaveResult(len(new_rows), duplicates)


def load_transactions():
    """Return all stored transactions with the columns expected by the app."""
    init_db()
    with _connect() as conn:
        df = pd.read_sql_query(
            """
            SELECT
                t.transaction_date AS Date,
                t.description AS Description,
                t.amount AS Amount,
                t.balance AS Balance,
                t.category AS Category,
                t.type AS Type,
                t.tx_hash AS tx_hash,
                s.month AS month,
                s.year AS year,
                s.filename AS filename
            FROM transactions AS t
            INNER JOIN statements AS s ON s.id = t.statement_id
            ORDER BY t.transaction_date, t.id
            """,
            conn,
        )
    if not df.empty:
        df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
        df["month"] = pd.to_numeric(df["month"], errors="coerce").astype("Int64")
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    return df


def list_statements():
    """Return imported statement metadata for the sidebar manager."""
    init_db()
    with _connect() as conn:
        return pd.read_sql_query(
            """
            SELECT
                s.filename,
                s.month,
                s.year,
                COUNT(t.id) AS num_rows
            FROM statements AS s
            LEFT JOIN transactions AS t ON t.statement_id = s.id
            GROUP BY s.id, s.filename, s.month, s.year
            ORDER BY s.year DESC, s.month DESC, s.filename
            """,
            conn,
        )


def delete_statement(filename):
    """Delete one statement and its transactions, without touching other data."""
    init_db()
    with _connect() as conn:
        conn.execute(
            "DELETE FROM statements WHERE filename = ?",
            (str(filename),),
        )


def get_db_stats():
    """Return (transaction_count, statement_count)."""
    init_db()
    with _connect() as conn:
        transaction_count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
        statement_count = conn.execute(
            "SELECT COUNT(*) FROM statements"
        ).fetchone()[0]
    return int(transaction_count), int(statement_count)


def load_budgets():
    """Return budget targets as {category: amount}."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT category, amount FROM budgets ORDER BY category"
        ).fetchall()
    return {row["category"]: float(row["amount"]) for row in rows}


def save_budget(category, amount):
    """Insert or update one spending target."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO budgets (category, amount, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(category) DO UPDATE SET
                amount = excluded.amount,
                updated_at = CURRENT_TIMESTAMP
            """,
            (str(category), float(amount)),
        )


def find_duplicate_statements():
    """Return statements whose transactions also appear in another statement.

    Columns: filename, month, year, duplicate_rows, total_rows, also_in.
    """
    init_db()
    with _connect() as conn:
        return pd.read_sql_query(
            """
            SELECT
                s.filename,
                s.month,
                s.year,
                COUNT(DISTINCT t.id) AS duplicate_rows,
                (SELECT COUNT(*) FROM transactions WHERE statement_id = s.id)
                    AS total_rows,
                GROUP_CONCAT(DISTINCT o.filename) AS also_in
            FROM transactions AS t
            INNER JOIN statements AS s ON s.id = t.statement_id
            INNER JOIN transactions AS t2
                ON t2.tx_hash = t.tx_hash AND t2.statement_id <> t.statement_id
            INNER JOIN statements AS o ON o.id = t2.statement_id
            GROUP BY s.id, s.filename, s.month, s.year
            ORDER BY s.year, s.month, s.filename
            """,
            conn,
        )


def load_overrides():
    """Return manual category overrides as {tx_hash: (category, type)}."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT tx_hash, category, type FROM category_overrides"
        ).fetchall()
    return {row["tx_hash"]: (row["category"], row["type"]) for row in rows}


def save_override(tx_hash, category=None, tx_type=None):
    """Insert or update one manual override, keyed by transaction fingerprint.

    Overrides are not tied to a statement, so they survive deleting and
    re-importing the statement.
    """
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO category_overrides (tx_hash, category, type, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(tx_hash) DO UPDATE SET
                category = excluded.category,
                type = excluded.type,
                updated_at = CURRENT_TIMESTAMP
            """,
            (str(tx_hash), category, tx_type),
        )


def delete_override(tx_hash):
    init_db()
    with _connect() as conn:
        conn.execute(
            "DELETE FROM category_overrides WHERE tx_hash = ?", (str(tx_hash),)
        )


def get_setting(key, default=None):
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (str(key),)
        ).fetchone()
    return default if row is None else row["value"]


def set_setting(key, value):
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (str(key), None if value is None else str(value)),
        )


def get_owner_names():
    """Account-holder names used to detect transfers between own accounts."""
    raw = get_setting("owner_names", "") or ""
    return [name.strip() for name in raw.split("\n") if name.strip()]


def set_owner_names(names):
    cleaned = [str(n).strip() for n in names if str(n).strip()]
    set_setting("owner_names", "\n".join(cleaned))


def load_custom_rules():
    """Return user rules in evaluation order, one keyword per rule.

    Each item: {"id", "keywords": [keyword], "category", "type_override"}.
    """
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, keyword, category, type FROM custom_rules ORDER BY position, id"
        ).fetchall()
    return [
        {
            "id": row["id"],
            "keywords": [row["keyword"]],
            "category": row["category"],
            "type_override": row["type"] or None,
        }
        for row in rows
    ]


def add_custom_rule(keyword, category, tx_type=None):
    """Add a user rule that is checked before all existing rules."""
    keyword = str(keyword or "").strip()
    if not keyword or not category:
        raise ValueError("A rule needs a keyword and a category.")
    init_db()
    with _connect() as conn:
        first = conn.execute("SELECT MIN(position) FROM custom_rules").fetchone()[0]
        position = (first if first is not None else 1) - 1
        conn.execute(
            "INSERT INTO custom_rules (keyword, category, type, position) VALUES (?, ?, ?, ?)",
            (keyword, str(category), tx_type or None, position),
        )


def replace_custom_rules(rules):
    """Replace all user rules with ``rules`` (iterable of (keyword, category, type)).

    Rows without a keyword or category are dropped; order is preserved.
    """
    cleaned = []
    for keyword, category, tx_type in rules:
        keyword = "" if keyword is None or pd.isna(keyword) else str(keyword).strip()
        category = "" if category is None or pd.isna(category) else str(category).strip()
        if tx_type is None or (not isinstance(tx_type, str) and pd.isna(tx_type)):
            tx_type = None
        if keyword and category:
            cleaned.append((keyword, category, tx_type or None))
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM custom_rules")
        conn.executemany(
            "INSERT INTO custom_rules (keyword, category, type, position) VALUES (?, ?, ?, ?)",
            [(k, c, t, i) for i, (k, c, t) in enumerate(cleaned)],
        )
    return len(cleaned)
