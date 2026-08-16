from config import CATEGORIES
from services.groq_client import chat_completion


def categorize(description):
    """Ask the Groq LLM to pick one category from CATEGORIES for a free-text expense description."""
    system_prompt = (
        "You are a strict classifier. Given an expense description, reply with "
        "exactly ONE category from this list, and nothing else:\n"
        f"{', '.join(CATEGORIES)}"
    )
    reply = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": description},
        ]
    )
    reply = reply.strip().strip(".")
    for category in CATEGORIES:
        if category.lower() == reply.lower():
            return category
    return "Other"


def categorize_batch(descriptions):
    """Categorize many descriptions in a single LLM call (used for statement
    imports, where calling categorize() once per row would be slow)."""
    if not descriptions:
        return []

    numbered = "\n".join(f"{i + 1}. {d}" for i, d in enumerate(descriptions))
    system_prompt = (
        "You are a strict classifier. For each numbered expense description, "
        "reply with the line number, a colon, then exactly ONE category from "
        f"this list: {', '.join(CATEGORIES)}. One per line, same order, "
        "nothing else. Example line: '1: Food'"
    )
    reply = chat_completion(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": numbered},
        ]
    )

    results = ["Other"] * len(descriptions)
    for line in reply.splitlines():
        if ":" not in line:
            continue
        idx_part, cat_part = line.split(":", 1)
        try:
            idx = int(idx_part.strip()) - 1
        except ValueError:
            continue
        if not 0 <= idx < len(results):
            continue
        cat_part = cat_part.strip().strip(".")
        for category in CATEGORIES:
            if category.lower() == cat_part.lower():
                results[idx] = category
                break

    return results
