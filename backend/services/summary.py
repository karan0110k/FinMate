from collections import defaultdict
from datetime import datetime


def build_summary(expenses):
    total = sum(e["amount"] for e in expenses)

    by_category = defaultdict(float)
    by_month = defaultdict(float)

    current_month = datetime.now().strftime("%Y-%m")

    # Find all months present in expenses
    all_months = sorted(
        list({e["date"][:7] for e in expenses if e.get("date") and len(e.get("date")) >= 7}),
        reverse=True,
    )
    active_month = current_month
    if current_month not in all_months and all_months:
        active_month = all_months[0]

    current_month_by_category = defaultdict(float)
    active_month_by_category = defaultdict(float)

    for e in expenses:
        cat = e.get("category", "Other")
        amt = float(e.get("amount", 0.0))
        by_category[cat] += amt

        date_str = str(e.get("date", ""))
        month_key = date_str[:7] if len(date_str) >= 7 else current_month
        by_month[month_key] += amt

        if month_key == current_month:
            current_month_by_category[cat] += amt

        if month_key == active_month:
            active_month_by_category[cat] += amt

    # Calculate effective totals per category so budget tracking works for both 
    # current month manual entries and PDF/CSV imported statements
    effective_category_totals = defaultdict(float)
    for cat, amt in by_category.items():
        if current_month_by_category.get(cat, 0) > 0:
            effective_category_totals[cat] = current_month_by_category[cat]
        elif active_month_by_category.get(cat, 0) > 0:
            effective_category_totals[cat] = active_month_by_category[cat]
        else:
            effective_category_totals[cat] = amt

    return {
        "total": round(total, 2),
        "by_category": [
            {"category": cat, "total": round(amount, 2)}
            for cat, amount in sorted(by_category.items(), key=lambda x: -x[1])
        ],
        "by_month": [
            {"month": month, "total": round(amount, 2)}
            for month, amount in sorted(by_month.items())
        ],
        "current_month": current_month,
        "active_month": active_month,
        "current_month_by_category": [
            {"category": cat, "total": round(amount, 2)}
            for cat, amount in effective_category_totals.items()
        ],
    }
