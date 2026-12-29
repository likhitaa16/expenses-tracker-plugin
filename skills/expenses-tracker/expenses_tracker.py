#!/usr/bin/env python3
"""Expense tracker: turns messy expense notes or CSV rows into a categorized summary.

Follows the rules in SKILL.md:
  * pulls out date, vendor, amount and category for each item
  * sorts items into Food, Transport, School / Tech or Other
  * prints the total, the top category and a table
  * lists anything without a clear amount under "Needs Review" instead of guessing
  * appends every expense to a ledger CSV so nothing is ever lost

Usage:
  python3 expenses_tracker.py "12/18 walmart 42.15, uber to campus 11.40"
  python3 expenses_tracker.py -f bank_export.csv
  pbpaste | python3 expenses_tracker.py
  python3 expenses_tracker.py --history
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

CATEGORIES = ("Food", "Transport", "School / Tech", "Other")

DEFAULT_LEDGER = Path(__file__).resolve().parent / "expenses.csv"
LEDGER_FIELDS = ("date", "vendor", "category", "amount", "logged_on")

# Words that describe what was bought. They are checked before the vendor's usual
# category, so "costco gas" is Transport and "notebook from target" is School / Tech.
ITEM_KEYWORDS = {
    "Food": (
        "grocery", "groceries", "coffee", "latte", "tea", "boba", "lunch", "dinner",
        "breakfast", "brunch", "snack", "snacks", "pizza", "burger", "burgers", "food",
        "restaurant", "takeout", "donut", "donuts", "bagel", "sandwich", "meal", "drinks",
        "diner", "cafe", "café", "grill", "bakery", "deli", "bistro", "pizzeria",
    ),
    "Transport": (
        "gas", "fuel", "parking", "toll", "tolls", "bus", "train", "metro", "subway",
        "taxi", "cab", "ride", "fare", "transit",
    ),
    "School / Tech": (
        "software", "subscription", "notebook", "notebooks", "textbook", "textbooks",
        "book", "books", "supplies", "pen", "pens", "pencil", "pencils", "binder",
        "calculator", "printing", "tuition", "laptop", "charger", "headphones", "app",
    ),
}

# (phrase to look for, name to show, usual category). Longer phrases are matched first,
# so "uber eats" wins over "uber" and "chatgpt plus" wins over "chatgpt".
VENDORS = (
    ("chatgpt plus", "ChatGPT Plus", "School / Tech"),
    ("chatgpt", "ChatGPT", "School / Tech"),
    ("claude", "Claude", "School / Tech"),
    ("github", "GitHub", "School / Tech"),
    ("notion", "Notion", "School / Tech"),
    ("adobe", "Adobe", "School / Tech"),
    ("spotify", "Spotify", "School / Tech"),
    ("netflix", "Netflix", "School / Tech"),
    ("hulu", "Hulu", "School / Tech"),
    ("youtube", "YouTube", "School / Tech"),
    ("apple", "Apple", "School / Tech"),
    ("google", "Google", "School / Tech"),
    ("starbucks", "Starbucks Coffee", "Food"),
    ("dunkin", "Dunkin'", "Food"),
    ("mcdonalds", "McDonald's", "Food"),
    ("chipotle", "Chipotle", "Food"),
    ("panera", "Panera Bread", "Food"),
    ("taco bell", "Taco Bell", "Food"),
    ("canes", "Raising Cane's", "Food"),
    ("chilis", "Chili's", "Food"),
    ("trader joes", "Trader Joe's", "Food"),
    ("whole foods", "Whole Foods", "Food"),
    ("kroger", "Kroger", "Food"),
    ("aldi", "Aldi", "Food"),
    ("walmart", "Walmart", "Food"),
    ("costco", "Costco", "Food"),
    ("uber eats", "Uber Eats", "Food"),
    ("ubereats", "Uber Eats", "Food"),
    ("doordash", "DoorDash", "Food"),
    ("grubhub", "Grubhub", "Food"),
    ("uber", "Uber", "Transport"),
    ("lyft", "Lyft", "Transport"),
    ("shell", "Shell", "Transport"),
    ("chevron", "Chevron", "Transport"),
    ("exxon", "Exxon", "Transport"),
    ("target", "Target", "Other"),
    ("amazon", "Amazon", "Other"),
    ("ulta", "Ulta", "Other"),
)
VENDORS = tuple(sorted(VENDORS, key=lambda v: len(v[0]), reverse=True))

# Words dropped when a vendor name has to be built from the note itself.
FILLER = {"at", "from", "to", "for", "the", "a", "an", "on", "in", "of", "paid", "spent", "bought"}

CSV_AMOUNT_HEADERS = ("amount", "cost", "price", "total", "spent", "debit")
CSV_DATE_HEADERS = ("date", "transaction date", "posted date", "posting date", "day")
CSV_VENDOR_HEADERS = ("vendor", "merchant", "place", "store", "payee", "name", "description", "item", "memo")
CSV_CATEGORY_HEADERS = ("category",)

DATE_RE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])")
ISO_DATE_RE = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
AMOUNT_RE = re.compile(r"(?<![\w/.])(\$?)(\d+(?:\.\d{1,2})?)(?![\w/])")
CENT = Decimal("0.01")


@dataclass
class Expense:
    date: str        # "MM/DD" or "n/a" (what the table shows)
    full_date: str   # "MM/DD/YYYY" when the year is known, otherwise same as date
    vendor: str
    category: str
    amount: Decimal


@dataclass
class ReviewItem:
    text: str
    reason: str


@dataclass
class Report:
    expenses: list[Expense]
    review: list[ReviewItem]

    @property
    def total(self) -> Decimal:
        return sum((e.amount for e in self.expenses), Decimal("0.00"))

    def by_category(self) -> dict[str, Decimal]:
        totals = {c: Decimal("0.00") for c in CATEGORIES}
        for e in self.expenses:
            totals[e.category] += e.amount
        return totals

    def top_category(self) -> tuple[str, Decimal] | None:
        totals = self.by_category()
        best = max(CATEGORIES, key=lambda c: totals[c])  # ties go to the earlier bucket
        return (best, totals[best]) if totals[best] > 0 else None


# ---------------------------------------------------------------- helpers

def money(value: str) -> Decimal | None:
    cleaned = value.strip().replace("$", "").replace(",", "")
    if cleaned.startswith("(") and cleaned.endswith(")"):  # accounting style (12.00)
        cleaned = cleaned[1:-1]
    try:
        return abs(Decimal(cleaned)).quantize(CENT, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def make_date(month: int, day: int, year: int | None) -> tuple[str, str] | None:
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    short = f"{month:02d}/{day:02d}"
    if year is not None:
        if year < 100:
            year += 2000
        return short, f"{short}/{year}"
    return short, short


def find_date(text: str) -> tuple[tuple[str, str] | None, str]:
    """Return ((display, full) or None, text with the date removed)."""
    m = ISO_DATE_RE.search(text)
    if m:
        found = make_date(int(m[2]), int(m[3]), int(m[1]))
        if found:
            return found, text[: m.start()] + " " + text[m.end():]
    m = DATE_RE.search(text)
    if m:
        found = make_date(int(m[1]), int(m[2]), int(m[3]) if m[3] else None)
        if found:
            return found, text[: m.start()] + " " + text[m.end():]
    return None, text


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("'", "").replace("’", "")).strip()


def has_word(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text) is not None


def nice_case(words: list[str]) -> str:
    """Capitalize words, keeping mixed case like "iPhone" but taming bank-export CAPS."""
    return " ".join(w if any(c.isupper() for c in w) and not w.isupper() else w.capitalize()
                    for w in words)


def guess_vendor_name(text: str) -> str:
    """Build a vendor name when it isn't one we know."""
    lowered = f" {text.lower()} "
    for marker in (" at ", " from ", " @ "):
        idx = lowered.rfind(marker)
        if idx != -1:
            after = text[idx - 1 + len(marker):].strip()
            if after:
                text = after
                break
    words = [w.strip(".:;-") for w in text.split()]
    words = [w for w in words if w and w.lower() not in FILLER]
    return nice_case(words)


def classify(text: str, vendor_hint: str | None = None) -> tuple[str, str]:
    """Return (vendor, category) for a description."""
    norm = normalize(text)
    known = next((v for v in VENDORS if has_word(norm, v[0])), None)

    category = None
    for cat, words in ITEM_KEYWORDS.items():
        if any(has_word(norm, w) for w in words):
            category = cat
            break
    if category is None:
        category = known[2] if known else "Other"

    if known:
        vendor = known[1]
    elif vendor_hint and vendor_hint.strip():
        vendor = nice_case(vendor_hint.split())
    else:
        vendor = guess_vendor_name(text) or "Unknown"
    return vendor, category


# ---------------------------------------------------------------- notes

def split_items(raw: str) -> list[str]:
    """Split free-form notes into one string per expense.

    Commas and semicolons separate items, except on a header-less CSV row like
    "12/18,walmart,42.15", where a piece that is only a date or only a number
    shows the commas are separating fields, not items.
    """
    items = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        pieces = [p.strip() for p in re.split(r"[,;]", line) if p.strip()]
        looks_like_row = len(pieces) > 1 and any(
            not re.search(r"[A-Za-z]", p) for p in pieces
        )
        if looks_like_row:
            items.append(" ".join(pieces))
        else:
            items.extend(pieces)
    return items


def parse_item(item: str) -> Expense | ReviewItem:
    found_date, rest = find_date(item)
    amounts = list(AMOUNT_RE.finditer(rest))
    if len(amounts) > 1:
        # "2 coffees 9.50": trust the number written like money.
        moneyish = [m for m in amounts if m[1] or "." in m[2]]
        if len(moneyish) == 1:
            amounts = moneyish
        else:
            return ReviewItem(item, "more than one possible amount")
    if not amounts:
        return ReviewItem(item, "missing amount")

    m = amounts[0]
    amount = money(m[2])
    description = (rest[: m.start()] + " " + rest[m.end():]).replace("$", " ")
    if not re.search(r"[A-Za-z]", description):
        return ReviewItem(item, "missing what it was for")

    vendor, category = classify(description)
    shown, full = found_date if found_date else ("n/a", "n/a")
    return Expense(shown, full, vendor, category, amount)


def parse_notes(raw: str) -> Report:
    report = Report([], [])
    for item in split_items(raw):
        result = parse_item(item)
        (report.expenses if isinstance(result, Expense) else report.review).append(result)
    return report


# ---------------------------------------------------------------- CSV with a header

def find_column(headers: list[str], wanted: tuple[str, ...]) -> int | None:
    lowered = [h.strip().lower() for h in headers]
    for name in wanted:
        if name in lowered:
            return lowered.index(name)
    return None


def looks_like_csv_with_header(raw: str) -> bool:
    first = next((l for l in raw.splitlines() if l.strip()), "")
    if "," not in first:
        return False
    headers = next(csv.reader([first]))
    return find_column(headers, CSV_AMOUNT_HEADERS) is not None


def parse_csv(raw: str) -> Report:
    report = Report([], [])
    rows = [r for r in csv.reader(io.StringIO(raw.strip())) if any(c.strip() for c in r)]
    headers, rows = rows[0], rows[1:]
    col_amount = find_column(headers, CSV_AMOUNT_HEADERS)
    col_date = find_column(headers, CSV_DATE_HEADERS)
    col_vendor = find_column(headers, CSV_VENDOR_HEADERS)
    col_category = find_column(headers, CSV_CATEGORY_HEADERS)

    def cell(row: list[str], col: int | None) -> str:
        return row[col].strip() if col is not None and col < len(row) else ""

    for row in rows:
        original = ",".join(row)
        amount = money(cell(row, col_amount)) if cell(row, col_amount) else None
        if amount is None:
            report.review.append(ReviewItem(original, "missing amount"))
            continue

        found_date, _ = find_date(cell(row, col_date))
        shown, full = found_date if found_date else ("n/a", "n/a")

        # Use every text column (except amount/date) to work out vendor and category.
        text_cols = [c for i, c in enumerate(row) if i not in (col_amount, col_date, col_category)]
        description = " ".join(c for c in text_cols if c.strip())
        if not re.search(r"[A-Za-z]", description):
            report.review.append(ReviewItem(original, "missing what it was for"))
            continue
        vendor, category = classify(description, vendor_hint=cell(row, col_vendor) or None)

        given = cell(row, col_category).lower()
        for bucket in CATEGORIES:
            if given == bucket.lower() or given == bucket.lower().replace(" / ", "/"):
                category = bucket
        report.expenses.append(Expense(shown, full, vendor, category, amount))
    return report


def parse(raw: str) -> Report:
    return parse_csv(raw) if looks_like_csv_with_header(raw) else parse_notes(raw)


# ---------------------------------------------------------------- output

def fmt(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def percent(part: Decimal, total: Decimal) -> str:
    if total == 0:
        return "0.0%"
    return f"{(part / total * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"


def category_breakdown(report: Report) -> list[str]:
    """Each category's amount and share of the total (SKILL.md step 5)."""
    totals = report.by_category()
    lines = ["| Category | Amount | % of Total |", "| :--- | :--- | :--- |"]
    lines += [f"| {c} | {fmt(totals[c])} | {percent(totals[c], report.total)} |" for c in CATEGORIES]
    return lines


def render(report: Report) -> str:
    top = report.top_category()
    lines = [
        f"**Total Spent:** {fmt(report.total)}",
        f"**Top Category:** {f'{top[0]} ({fmt(top[1])})' if top else 'n/a'}",
    ]
    if report.expenses:
        lines += ["", *category_breakdown(report)]
        lines += ["", "| Date | Vendor | Category | Amount |", "| :--- | :--- | :--- | :--- |"]
        for e in report.expenses:
            vendor = e.vendor.replace("|", "\\|")
            lines.append(f"| {e.date} | {vendor} | {e.category} | {fmt(e.amount)} |")
    if report.review:
        lines += ["", "**Needs Review**"]
        lines += [f"- `{r.text}` ({r.reason})" for r in report.review]
    return "\n".join(lines)


# ---------------------------------------------------------------- ledger

def save(report: Report, ledger: Path, today: date | None = None) -> int:
    if not report.expenses:
        return 0
    logged_on = (today or date.today()).isoformat()
    is_new = not ledger.exists() or ledger.stat().st_size == 0
    with ledger.open("a", newline="") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(LEDGER_FIELDS)
        for e in report.expenses:
            writer.writerow([e.full_date, e.vendor, e.category, f"{e.amount:.2f}", logged_on])
    return len(report.expenses)


def load_history(ledger: Path) -> Report:
    report = Report([], [])
    if not ledger.exists():
        return report
    with ledger.open(newline="") as f:
        for row in csv.DictReader(f):
            amount = money(row.get("amount", ""))
            category = row.get("category", "Other")
            if amount is None:
                continue
            if category not in CATEGORIES:
                category = "Other"
            full = row.get("date") or "n/a"
            report.expenses.append(Expense(full[:5] if full != "n/a" else "n/a", full,
                                           row.get("vendor", ""), category, amount))
    return report


def render_history(report: Report, ledger: Path) -> str:
    if not report.expenses:
        return f"No expenses saved yet in {ledger}."
    top = report.top_category()
    lines = [
        f"**All-Time Total:** {fmt(report.total)} across {len(report.expenses)} expenses",
        f"**Top Category:** {top[0]} ({fmt(top[1])})" if top else "**Top Category:** n/a",
        "",
        *category_breakdown(report),
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Categorize expense notes or CSV rows and total them up.")
    parser.add_argument("text", nargs="*", help="expense notes, e.g. \"12/18 walmart 42.15, uber 11.40\"")
    parser.add_argument("-f", "--file", type=Path, help="read notes or a CSV from this file")
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER,
                        help=f"where expenses are saved (default: {DEFAULT_LEDGER.name})")
    parser.add_argument("--no-save", action="store_true", help="show the summary without saving")
    parser.add_argument("--history", action="store_true", help="show totals for everything saved so far")
    args = parser.parse_args(argv)

    if args.history:
        print(render_history(load_history(args.ledger), args.ledger))
        return 0

    # "python3 expenses_tracker.py my_expenses.csv" works the same as using -f.
    if not args.file and len(args.text) == 1 and Path(args.text[0]).expanduser().is_file():
        args.file = Path(args.text[0]).expanduser()

    if args.file:
        raw = args.file.read_text()
    elif args.text:
        raw = " ".join(args.text)
    elif not sys.stdin.isatty():
        raw = sys.stdin.read()
    else:
        parser.error("give expense notes as text, with -f FILE, or piped in")

    report = parse(raw)
    print(render(report))
    if not args.no_save:
        saved = save(report, args.ledger)
        if saved:
            print(f"\nSaved {saved} expense{'s' if saved != 1 else ''} to {args.ledger.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
