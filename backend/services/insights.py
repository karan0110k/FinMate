from collections import defaultdict
from datetime import datetime, timedelta

from services.groq_client import chat_completion


def _sum_by_category(expenses, start, end):
    totals = defaultdict(float)
    for e in expenses:
        if start <= e["date"] <= end:
            totals[e["category"]] += e["amount"]
    return totals


def generate_insights(expenses):
    """Compare the last 30 days to the 30 days before that, and ask the LLM
    to turn the numbers into a few plain-English observations."""
    if not expenses:
        return "No expenses recorded yet — add a few to get insights."

    today = datetime.now().date()
    this_period = _sum_by_category(
        expenses, (today - timedelta(days=29)).isoformat(), today.isoformat()
    )
    prev_period = _sum_by_category(
        expenses,
        (today - timedelta(days=59)).isoformat(),
        (today - timedelta(days=30)).isoformat(),
    )

    categories = sorted(set(this_period) | set(prev_period))
    lines = ["Last 30 days vs. the 30 days before that, by category:"]
    for cat in categories:
        lines.append(f"- {cat}: {this_period.get(cat, 0):.2f} vs {prev_period.get(cat, 0):.2f}")

    system_prompt = (
        "You are a personal finance assistant. Given this spending comparison, "
        "write 3-5 short, concrete bullet-point insights: notable increases or "
        "decreases, trends, and one practical suggestion. Keep it friendly and "
        "concise. Each bullet on its own line, starting with '-'."
    )
    return chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n".join(lines)},
        ],
        temperature=0.4,
    )
