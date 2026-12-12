#!/usr/bin/env python3
"""Expense Tracker: add, edit and delete income/expense records in SQLite,
filter by date and category, and print monthly summaries."""
import argparse
import sqlite3
from datetime import date, datetime

DB_PATH = "expenses.db"


def connect(path=DB_PATH):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute(
        """CREATE TABLE IF NOT EXISTS transactions (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            type     TEXT NOT NULL CHECK (type IN ('income', 'expense')),
            category TEXT NOT NULL,
            amount   REAL NOT NULL CHECK (amount > 0),
            date     TEXT NOT NULL,
            note     TEXT DEFAULT ''
        )"""
    )
    return db


def valid_date(s):
    return datetime.strptime(s, "%Y-%m-%d").strftime("%Y-%m-%d")


def add(db, type_, category, amount, on, note=""):
    cur = db.execute(
        "INSERT INTO transactions (type, category, amount, date, note) VALUES (?, ?, ?, ?, ?)",
        (type_, category, amount, valid_date(on), note),
    )
    db.commit()
    return cur.lastrowid


def edit(db, id_, **fields):
    allowed = {"type", "category", "amount", "date", "note"}
    fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if "date" in fields:
        fields["date"] = valid_date(fields["date"])
    if not fields:
        return 0
    sets = ", ".join(f"{k} = ?" for k in fields)
    cur = db.execute(f"UPDATE transactions SET {sets} WHERE id = ?", (*fields.values(), id_))
    db.commit()
    return cur.rowcount


def delete(db, id_):
    cur = db.execute("DELETE FROM transactions WHERE id = ?", (id_,))
    db.commit()
    return cur.rowcount


def filter_records(db, month=None, category=None, start=None, end=None):
    q, p = "SELECT * FROM transactions WHERE 1=1", []
    if month:
        q += " AND strftime('%Y-%m', date) = ?"
        p.append(month)
    if start:
        q += " AND date >= ?"
        p.append(start)
    if end:
        q += " AND date <= ?"
        p.append(end)
    if category:
        q += " AND category = ? COLLATE NOCASE"
        p.append(category)
    return db.execute(q + " ORDER BY date DESC, id DESC", p).fetchall()


def monthly_summary(db, month):
    row = db.execute(
        """SELECT
             COALESCE(SUM(CASE WHEN type = 'income'  THEN amount END), 0) AS income,
             COALESCE(SUM(CASE WHEN type = 'expense' THEN amount END), 0) AS expenses
           FROM transactions WHERE strftime('%Y-%m', date) = ?""",
        (month,),
    ).fetchone()
    by_cat = db.execute(
        """SELECT category, SUM(amount) AS total FROM transactions
           WHERE type = 'expense' AND strftime('%Y-%m', date) = ?
           GROUP BY category ORDER BY total DESC""",
        (month,),
    ).fetchall()
    return {
        "month": month,
        "income": row["income"],
        "expenses": row["expenses"],
        "balance": row["income"] - row["expenses"],
        "by_category": [(r["category"], r["total"]) for r in by_cat],
    }


def print_records(rows):
    if not rows:
        print("No records found.")
        return
    print(f"{'ID':>4}  {'Date':<10}  {'Type':<7}  {'Category':<12}  {'Amount':>10}  Note")
    for r in rows:
        sign = "+" if r["type"] == "income" else "-"
        print(f"{r['id']:>4}  {r['date']:<10}  {r['type']:<7}  {r['category']:<12}  "
              f"{sign}{r['amount']:>9.2f}  {r['note']}")


def print_summary(s):
    print(f"\nSummary for {s['month']}")
    print("-" * 32)
    print(f"Total income   : {s['income']:>10.2f}")
    print(f"Total expenses : {s['expenses']:>10.2f}")
    print(f"Remaining      : {s['balance']:>10.2f}")
    if s["by_category"]:
        print("\nSpending by category")
        for cat, total in s["by_category"]:
            share = total / s["expenses"] * 100 if s["expenses"] else 0
            print(f"  {cat:<12} {total:>10.2f}  {share:5.1f}%  {'#' * int(share / 4)}")


def main():
    p = argparse.ArgumentParser(description="Expense Tracker (Python + SQLite)")
    p.add_argument("--db", default=DB_PATH, help="database file (default: expenses.db)")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="add a transaction")
    a.add_argument("type", choices=["income", "expense"])
    a.add_argument("category")
    a.add_argument("amount", type=float)
    a.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (default: today)")
    a.add_argument("--note", default="")

    e = sub.add_parser("edit", help="edit a transaction by id")
    e.add_argument("id", type=int)
    e.add_argument("--type", choices=["income", "expense"])
    e.add_argument("--category")
    e.add_argument("--amount", type=float)
    e.add_argument("--date")
    e.add_argument("--note")

    d = sub.add_parser("delete", help="delete a transaction by id")
    d.add_argument("id", type=int)

    l = sub.add_parser("list", help="list/filter transactions")
    l.add_argument("--month", help="YYYY-MM")
    l.add_argument("--category")
    l.add_argument("--from", dest="start", help="YYYY-MM-DD")
    l.add_argument("--to", dest="end", help="YYYY-MM-DD")

    s = sub.add_parser("summary", help="monthly summary report")
    s.add_argument("--month", default=date.today().strftime("%Y-%m"), help="YYYY-MM")

    args = p.parse_args()
    db = connect(args.db)
    try:
        if args.cmd == "add":
            print(f"Added transaction #{add(db, args.type, args.category, args.amount, args.date, args.note)}")
        elif args.cmd == "edit":
            n = edit(db, args.id, type=args.type, category=args.category,
                     amount=args.amount, date=args.date, note=args.note)
            print("Updated." if n else "No matching record or nothing to change.")
        elif args.cmd == "delete":
            print("Deleted." if delete(db, args.id) else "No matching record.")
        elif args.cmd == "list":
            print_records(filter_records(db, args.month, args.category, args.start, args.end))
        elif args.cmd == "summary":
            print_summary(monthly_summary(db, args.month))
    except (ValueError, sqlite3.IntegrityError) as err:
        print(f"Error: {err}")


if __name__ == "__main__":
    main()
