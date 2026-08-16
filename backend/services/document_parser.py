import csv
import io
import json
import re
from datetime import datetime

from services.groq_client import chat_completion

DATE_ALIASES = [
    "date", "transaction date", "posted date", "trans date", "value date",
    "txn date", "post date", "booking date", "trade date", "time", "timestamp"
]
DESC_ALIASES = [
    "description", "details", "narrative", "memo", "payee", "particulars",
    "reference", "merchant", "name", "title", "item", "store", "remarks",
    "transaction details", "transaction description", "notes", "concept", "summary"
]
AMOUNT_ALIASES = [
    "amount", "value", "transaction amount", "total", "price", "cost",
    "spent", "charge", "amount ($)", "amount(usd)", "sum", "paid"
]
DEBIT_ALIASES = [
    "debit", "withdrawal", "debit amount", "money out", "outflow",
    "debit ($)", "debit (usd)", "expense"
]

DATE_FORMATS = [
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%m/%d/%y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%m-%d-%y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%Y/%m/%d",
    "%Y.%m.%d",
    "%d.%m.%Y",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
]


def _match_column(fieldnames, aliases):
    lowered = {f: f.strip().lower() for f in fieldnames if f}
    for field, low in lowered.items():
        if low in aliases:
            return field
    for field, low in lowered.items():
        if any(alias in low for alias in aliases):
            return field
    return None


def _parse_date(raw):
    raw = (raw or "").strip()
    if not raw:
        return datetime.now().date().isoformat()
    if " " in raw and ":" in raw:
        raw = raw.split(" ")[0]
    elif "T" in raw and ":" in raw:
        raw = raw.split("T")[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return datetime.now().date().isoformat()


def _parse_amount(raw):
    if raw is None:
        return None
    raw_str = str(raw).strip()
    if raw_str.startswith("(") and raw_str.endswith(")"):
        raw_str = raw_str[1:-1]
    cleaned = (
        raw_str.replace(",", "")
        .replace("$", "")
        .replace("€", "")
        .replace("£", "")
        .replace("₹", "")
        .strip()
    )
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        return abs(val) if val != 0 else None
    except ValueError:
        return None


def parse_csv(file_bytes):
    """Parse a bank-statement-style CSV into raw transactions.

    Tries standard CSV parsing first, searching for header rows and matching
    column names. If code-based parsing yields no transactions, falls back
    to LLM extraction.
    """
    text = file_bytes.decode("utf-8-sig", errors="ignore")
    if not text.strip():
        return []

    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []

    delimiter = ","
    if ";" in text and text.count(";") > text.count(","):
        delimiter = ";"
    elif "\t" in text and text.count("\t") > text.count(","):
        delimiter = "\t"

    best_header_idx = 0
    max_matches = 0
    for idx, line in enumerate(lines[:10]):
        row_fields = [f.strip() for f in line.split(delimiter)]
        date_col = _match_column(row_fields, DATE_ALIASES)
        desc_col = _match_column(row_fields, DESC_ALIASES)
        amount_col = _match_column(row_fields, AMOUNT_ALIASES) or _match_column(row_fields, DEBIT_ALIASES)
        
        matches = sum(1 for c in [date_col, desc_col, amount_col] if c is not None)
        if matches > max_matches:
            max_matches = matches
            best_header_idx = idx

    csv_text_from_header = "\n".join(lines[best_header_idx:])
    reader = csv.DictReader(io.StringIO(csv_text_from_header), delimiter=delimiter)
    
    transactions = []
    if reader.fieldnames:
        date_col = _match_column(reader.fieldnames, DATE_ALIASES)
        desc_col = _match_column(reader.fieldnames, DESC_ALIASES)
        amount_col = _match_column(reader.fieldnames, AMOUNT_ALIASES)
        debit_col = _match_column(reader.fieldnames, DEBIT_ALIASES)

        for row in reader:
            description = (row.get(desc_col) or "").strip() if desc_col else ""
            if not description:
                for k, v in row.items():
                    if k and k not in (date_col, amount_col, debit_col) and v and not _parse_amount(v):
                        description = str(v).strip()
                        break

            amount = None
            if amount_col:
                amount = _parse_amount(row.get(amount_col))
            elif debit_col:
                amount = _parse_amount(row.get(debit_col))
            elif not amount_col and not debit_col:
                for k, v in row.items():
                    if k != date_col:
                        amt = _parse_amount(v)
                        if amt is not None:
                            amount = amt
                            break

            if not description or amount is None:
                continue

            date = _parse_date(row.get(date_col)) if date_col else datetime.now().date().isoformat()

            transactions.append(
                {"date": date, "description": description, "amount": amount}
            )

    if not transactions:
        transactions = _extract_transactions_via_llm(text[:12000])

    return transactions


def parse_pdf(file_bytes):
    """Extract transactions from a PDF bank/card statement."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages).strip()

    if not text:
        return []

    return _extract_transactions_via_llm(text[:12000])


def _extract_transactions_via_llm(text):
    system_prompt = (
        "You extract financial transactions from raw bank/credit-card statement "
        "text or CSV file contents. Reply with ONLY a JSON array, no prose, no markdown fences. "
        'Each item must look like: {"date": "YYYY-MM-DD", "description": "...", '
        '"amount": 12.34}. Only include money going OUT (purchases/payments/debits), '
        "skip deposits, starting/ending balances, and headers. Amount must be a positive number. "
        "If date is missing, use today's date."
    )

    try:
        reply = chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            temperature=0,
        )
    except Exception:
        return []

    cleaned = reply.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"```$", "", cleaned, flags=re.MULTILINE).strip()

    match_array = re.search(r"\[[\s\S]*\]", cleaned)
    match_obj = re.search(r"\{[\s\S]*\}", cleaned)

    data = None
    if match_array:
        try:
            data = json.loads(match_array.group(0))
        except json.JSONDecodeError:
            pass

    if data is None and match_obj:
        try:
            obj = json.loads(match_obj.group(0))
            if isinstance(obj, dict):
                for v in obj.values():
                    if isinstance(v, list):
                        data = v
                        break
        except json.JSONDecodeError:
            pass

    if not isinstance(data, list):
        return []

    transactions = []
    today = datetime.now().date().isoformat()
    for item in data:
        if not isinstance(item, dict):
            continue
        date = item.get("date") or today
        description = item.get("description") or item.get("details") or item.get("payee") or ""
        amount = item.get("amount") or item.get("debit") or item.get("value")

        amount_val = _parse_amount(amount)
        if not str(description).strip() or amount_val is None:
            continue

        parsed_date = _parse_date(str(date))
        transactions.append(
            {
                "date": parsed_date,
                "description": str(description).strip(),
                "amount": amount_val,
            }
        )

    return transactions
