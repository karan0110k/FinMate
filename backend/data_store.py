import json
import os
import threading
import uuid
from datetime import datetime, timezone

from config import DATA_FILE

_lock = threading.Lock()


def _read_raw():
    if not os.path.exists(DATA_FILE):
        return {"users": [], "expenses": []}
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("users", [])
    data.setdefault("expenses", [])
    data.setdefault("budgets", [])
    return data


def _write_raw(data):
    tmp_path = DATA_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_path, DATA_FILE)


# --- users ---


def find_user_by_username(username):
    username = username.lower()
    with _lock:
        data = _read_raw()
    for u in data["users"]:
        if u["username"].lower() == username:
            return u
    return None


def create_user(username, password_hash):
    with _lock:
        data = _read_raw()
        if any(u["username"].lower() == username.lower() for u in data["users"]):
            raise ValueError("username already taken")
        user = {
            "id": str(uuid.uuid4()),
            "username": username,
            "password_hash": password_hash,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        data["users"].append(user)
        _write_raw(data)
    return user


# --- expenses (always scoped to the owning user) ---


def get_expenses(user_id):
    with _lock:
        data = _read_raw()
    return [e for e in data["expenses"] if e["user_id"] == user_id]


def add_expense(user_id, amount, description, category, date):
    expense = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "amount": round(float(amount), 2),
        "description": description.strip(),
        "category": category,
        "date": date,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    with _lock:
        data = _read_raw()
        data["expenses"].append(expense)
        _write_raw(data)
    return expense


def delete_expense(user_id, expense_id):
    with _lock:
        data = _read_raw()
        before = len(data["expenses"])
        data["expenses"] = [
            e
            for e in data["expenses"]
            if not (e["id"] == expense_id and e["user_id"] == user_id)
        ]
        deleted = len(data["expenses"]) != before
        if deleted:
            _write_raw(data)
    return deleted


# --- budgets (one monthly limit per user per category) ---


def get_budgets(user_id):
    with _lock:
        data = _read_raw()
    return [b for b in data["budgets"] if b["user_id"] == user_id]


def set_budget(user_id, category, limit):
    with _lock:
        data = _read_raw()
        for b in data["budgets"]:
            if b["user_id"] == user_id and b["category"] == category:
                b["limit"] = limit
                _write_raw(data)
                return b
        budget = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "category": category,
            "limit": limit,
        }
        data["budgets"].append(budget)
        _write_raw(data)
    return budget


def delete_budget(user_id, category):
    with _lock:
        data = _read_raw()
        before = len(data["budgets"])
        data["budgets"] = [
            b
            for b in data["budgets"]
            if not (b["user_id"] == user_id and b["category"] == category)
        ]
        deleted = len(data["budgets"]) != before
        if deleted:
            _write_raw(data)
    return deleted
