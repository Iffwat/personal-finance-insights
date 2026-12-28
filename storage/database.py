"""Local SQLite persistence for Personal Finance Insights.

The database lives in the user's home folder (PersonalFinanceInsights/), outside
the app folder, so replacing the app with a newer version keeps the data. Set
FINANCE_DATA_DIR to keep it somewhere else.
"""
from collections import Counter, namedtuple
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import sqlite3
from contextlib import contextmanager

import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent
# Where versions before the home-folder move kept the database.
LEGACY_DATA_DIR = PROJECT_DIR / "data"
HOME_DATA_DIR = Path.home() / "PersonalFinanceInsights"
DATA_DIR = Path(os.environ.get("FINANCE_DATA_DIR") or HOME_DATA_DIR).expanduser()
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


# ── Schema migrations ────────────────────────────────────────────────────────
# Each migration runs once, in order; PRAGMA user_version records the last one
# applied. Migrations must be idempotent enough to run on databases created
# before versioning existed (user_version 0 with some tables present).


def _migration_1_base_schema(conn):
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
    # Databases from before tx_hash existed: add it and backfill.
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


def _migration_2_savings_goals(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS savings_goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            target_amount REAL NOT NULL,
            target_date TEXT,
            source TEXT NOT NULL DEFAULT 'manual',
            manual_amount REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )


def _migration_3_tax_and_claims(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tax_tags (
            tx_hash TEXT PRIMARY KEY,
            relief_id TEXT NOT NULL DEFAULT '',
            receipt INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS claims (
            tx_hash TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'open',
            paid_by TEXT,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_claims_paid_by ON claims(paid_by);
        """
    )


def _migration_4_money_plans(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS money_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            total REAL NOT NULL,
            items TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )


MIGRATIONS = [
    _migration_1_base_schema,
    _migration_2_savings_goals,
    _migration_3_tax_and_claims,
    _migration_4_money_plans,
]
SCHEMA_VERSION = len(MIGRATIONS)
_initialized_paths = set()


def schema_version():
    with _connect() as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def _migrate_legacy_data():
    """Copy data kept inside the app folder to the home folder, once.

    Only fills an empty home folder, never a custom location. The old copy is
    left where it was.
    """
    legacy_db = LEGACY_DATA_DIR / "finance.sqlite3"
    if DB_PATH != HOME_DATA_DIR / "finance.sqlite3" or DB_PATH.exists() or not legacy_db.exists():
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    legacy_backups = LEGACY_DATA_DIR / BACKUP_DIR_NAME
    if legacy_backups.is_dir():
        shutil.copytree(legacy_backups, DATA_DIR / BACKUP_DIR_NAME, dirs_exist_ok=True)
    # The database goes last and is renamed into place, so an interrupted copy
    # is retried on the next start instead of leaving half a database.
    partial = DB_PATH.with_name(DB_PATH.name + ".migrating")
    partial.unlink(missing_ok=True)
    source = sqlite3.connect(str(legacy_db))
    target = sqlite3.connect(str(partial))
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    os.replace(partial, DB_PATH)


def init_db():
    """Create or upgrade the local database schema (cheap after the first call)."""
    key = str(DB_PATH)
    if key in _initialized_paths and DB_PATH.exists():
        return
    _migrate_legacy_data()
    with _connect() as conn:
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        if current > SCHEMA_VERSION:
            raise RuntimeError(
                f"The database was created by a newer version of the app "
                f"(schema {current}, this app supports {SCHEMA_VERSION})."
            )
        for version in range(current + 1, SCHEMA_VERSION + 1):
            MIGRATIONS[version - 1](conn)
            conn.execute(f"PRAGMA user_version = {version}")
    _initialized_paths.add(key)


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


def load_periods():
    """Life periods as {id, name, start, end}, months written "YYYY-MM".

    Kept as one setting rather than a table, so an older version of the app
    can still open the database.
    """
    try:
        periods = json.loads(get_setting("life_periods", "[]") or "[]")
    except ValueError:
        return []
    return periods if isinstance(periods, list) else []


def save_period(period, period_id=None):
    """Add {name, start, end}, or replace the period ``period_id``. Returns its id."""
    periods = load_periods()
    if period_id is None:
        period_id = max((p["id"] for p in periods), default=0) + 1
    periods = [p for p in periods if p["id"] != period_id]
    periods.append({**period, "id": int(period_id)})
    set_setting("life_periods", json.dumps(periods))
    return int(period_id)


def delete_period(period_id):
    set_setting("life_periods", json.dumps([p for p in load_periods() if p["id"] != period_id]))


def load_hidden_recurring():
    """Merchants removed from the Recurring page."""
    try:
        names = json.loads(get_setting("recurring_hidden", "[]") or "[]")
    except ValueError:
        return []
    return [str(n) for n in names] if isinstance(names, list) else []


def set_hidden_recurring(names):
    set_setting("recurring_hidden", json.dumps(sorted(set(names))))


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


# ── Backup, restore and delete-all ───────────────────────────────────────────
BACKUP_DIR_NAME = "backups"
USER_TABLES = [
    "transactions", "statements", "budgets", "category_overrides",
    "settings", "custom_rules", "savings_goals", "tax_tags", "claims",
    "money_plans",
]


def backup_bytes():
    """Return a consistent copy of the whole database as SQLite file bytes."""
    import tempfile

    init_db()
    with tempfile.TemporaryDirectory() as tmp:
        target_path = Path(tmp) / "backup.sqlite3"
        source = sqlite3.connect(str(DB_PATH))
        target = sqlite3.connect(str(target_path))
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        return target_path.read_bytes()


def _write_safety_backup(reason):
    """Keep a copy of the current database before a destructive action."""
    import datetime

    if not DB_PATH.exists():
        return None
    folder = DATA_DIR / BACKUP_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = folder / f"before-{reason}-{stamp}.sqlite3"
    path.write_bytes(backup_bytes())
    return path


def restore_backup(data):
    """Replace the database with backup ``data`` (bytes of a SQLite file).

    The file is validated first; the current database is saved to
    the data folder's backups/ before it is replaced. Returns the safety-backup path.
    """
    import tempfile

    if not data or not bytes(data[:16]).startswith(b"SQLite format 3"):
        raise ValueError("This is not a database backup from this app.")
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / "restore.sqlite3"
        candidate.write_bytes(bytes(data))
        conn = sqlite3.connect(str(candidate))
        try:
            ok = conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        except sqlite3.DatabaseError as exc:
            raise ValueError("The backup file is damaged or not a database.") from exc
        finally:
            conn.close()
        if not ok:
            raise ValueError("The backup file failed SQLite's integrity check.")
        if not {"statements", "transactions"}.issubset(tables):
            raise ValueError("This is not a database backup from this app.")
        if version > SCHEMA_VERSION:
            raise ValueError("This backup was made by a newer version of the app.")

        safety = _write_safety_backup("restore")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        restored = sqlite3.connect(str(candidate))
        target = sqlite3.connect(str(DB_PATH))
        try:
            restored.backup(target)
        finally:
            target.close()
            restored.close()
    _initialized_paths.discard(str(DB_PATH))
    init_db()  # upgrade an older backup to the current schema
    return safety


def delete_all_data():
    """Erase every statement, transaction, rule, budget, goal, plan and setting.

    A safety copy is written to the backups/ folder first. Returns its path.
    """
    init_db()
    safety = _write_safety_backup("delete-all")
    with _connect() as conn:
        for table in USER_TABLES:
            conn.execute(f"DELETE FROM {table}")
    # VACUUM cannot run inside a transaction, and the file must be closed
    # afterwards (on Windows an open handle keeps the file locked).
    conn = sqlite3.connect(str(DB_PATH))
    try:
        conn.execute("VACUUM")
    finally:
        conn.close()
    return safety


# ── Savings goals ────────────────────────────────────────────────────────────
GOAL_SOURCES = ("tabung", "manual")


def load_goals():
    init_db()
    with _connect() as conn:
        return pd.read_sql_query(
            """
            SELECT id, name, target_amount, target_date, source, manual_amount
            FROM savings_goals ORDER BY id
            """,
            conn,
        )


def save_goal(name, target_amount, target_date=None, source="manual",
              manual_amount=0.0, goal_id=None):
    """Create a goal, or update it when ``goal_id`` is given. Returns its id."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("A goal needs a name.")
    if float(target_amount) <= 0:
        raise ValueError("The target amount must be more than zero.")
    if source not in GOAL_SOURCES:
        raise ValueError(f"Unknown goal source: {source}")
    date_text = None if target_date is None or pd.isna(target_date) or target_date == "" else str(target_date)
    init_db()
    with _connect() as conn:
        if goal_id is None:
            cursor = conn.execute(
                """
                INSERT INTO savings_goals (name, target_amount, target_date, source, manual_amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, float(target_amount), date_text, source, float(manual_amount or 0)),
            )
            return int(cursor.lastrowid)
        conn.execute(
            """
            UPDATE savings_goals SET name = ?, target_amount = ?, target_date = ?,
                source = ?, manual_amount = ? WHERE id = ?
            """,
            (name, float(target_amount), date_text, source, float(manual_amount or 0), int(goal_id)),
        )
        return int(goal_id)


def delete_goal(goal_id):
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM savings_goals WHERE id = ?", (int(goal_id),))


# ── Money plans ──────────────────────────────────────────────────────────────
def load_plans():
    """Return plans, newest first, each with its list of items."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT id, name, total, items FROM money_plans ORDER BY id DESC").fetchall()
    return [{**dict(row), "items": json.loads(row["items"])} for row in rows]


def save_plan(name, total, items, plan_id=None):
    """Create a plan, or update it when ``plan_id`` is given. Returns its id."""
    name = str(name or "").strip()
    if not name:
        raise ValueError("A plan needs a name.")
    if float(total) <= 0:
        raise ValueError("The amount must be more than zero.")
    values = (name, float(total), json.dumps(items))
    init_db()
    with _connect() as conn:
        if plan_id is None:
            cursor = conn.execute("INSERT INTO money_plans (name, total, items) VALUES (?, ?, ?)", values)
            return int(cursor.lastrowid)
        conn.execute("UPDATE money_plans SET name = ?, total = ?, items = ? WHERE id = ?",
                     (*values, int(plan_id)))
        return int(plan_id)


def delete_plan(plan_id):
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM money_plans WHERE id = ?", (int(plan_id),))


# ── Tax relief tags ──────────────────────────────────────────────────────────
# relief_id '' means "reviewed: not claimable", so a suggestion is not shown
# again. Keyed by transaction fingerprint, like category overrides.


def load_tax_tags():
    """Return {tx_hash: (relief_id, receipt_kept)}."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT tx_hash, relief_id, receipt FROM tax_tags").fetchall()
    return {row["tx_hash"]: (row["relief_id"], bool(row["receipt"])) for row in rows}


def save_tax_tags(tags):
    """Insert or update tags given as {tx_hash: (relief_id, receipt_kept)}."""
    init_db()
    with _connect() as conn:
        conn.executemany(
            """
            INSERT INTO tax_tags (tx_hash, relief_id, receipt, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(tx_hash) DO UPDATE SET
                relief_id = excluded.relief_id,
                receipt = excluded.receipt,
                updated_at = CURRENT_TIMESTAMP
            """,
            [(str(h), relief or "", int(bool(receipt))) for h, (relief, receipt) in tags.items()],
        )


def delete_tax_tags(tx_hashes):
    init_db()
    with _connect() as conn:
        conn.executemany("DELETE FROM tax_tags WHERE tx_hash = ?", [(str(h),) for h in tx_hashes])


# ── Work expense claims ──────────────────────────────────────────────────────
CLAIM_STATUSES = ("open", "rejected")


def load_claims():
    """Return claims as a DataFrame: tx_hash, status, paid_by, note."""
    init_db()
    with _connect() as conn:
        return pd.read_sql_query(
            "SELECT tx_hash, status, paid_by, note FROM claims ORDER BY created_at", conn
        )


def set_claimed(tx_hashes, claimed):
    """Mark expenses as claimable from an employer, or unmark them."""
    init_db()
    rows = [(str(h),) for h in tx_hashes]
    with _connect() as conn:
        if claimed:
            conn.executemany("INSERT OR IGNORE INTO claims (tx_hash) VALUES (?)", rows)
        else:
            conn.executemany("DELETE FROM claims WHERE tx_hash = ?", rows)


def set_claim_status(tx_hash, status):
    if status not in CLAIM_STATUSES:
        raise ValueError(f"Unknown claim status: {status}")
    init_db()
    with _connect() as conn:
        conn.execute("UPDATE claims SET status = ? WHERE tx_hash = ?", (status, str(tx_hash)))


def link_claims(claim_hashes, payment_hash):
    """Record that a reimbursement payment paid these claims (None unlinks)."""
    init_db()
    with _connect() as conn:
        conn.executemany(
            "UPDATE claims SET paid_by = ? WHERE tx_hash = ?",
            [(None if payment_hash is None else str(payment_hash), str(h)) for h in claim_hashes],
        )


def unlink_payment(payment_hash):
    init_db()
    with _connect() as conn:
        conn.execute("UPDATE claims SET paid_by = NULL WHERE paid_by = ?", (str(payment_hash),))
