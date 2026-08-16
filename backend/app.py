import csv
import io

from flask import Flask, Response, jsonify, request
from flask_cors import CORS

import data_store
from config import CATEGORIES
from services.auth import generate_token, hash_password, require_auth, verify_password
from services.categorizer import categorize, categorize_batch
from services.document_parser import parse_csv, parse_pdf
from services.insights import generate_insights
from services.rag import answer_question
from services.summary import build_summary

app = Flask(__name__)
CORS(app)


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.get("/api/categories")
def get_categories():
    return jsonify(CATEGORIES)


# --- auth ---


@app.post("/api/auth/signup")
def signup():
    body = request.get_json(force=True) or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""

    if len(username) < 3 or len(password) < 6:
        return jsonify(
            {"error": "username must be 3+ characters, password 6+ characters"}
        ), 400

    try:
        user = data_store.create_user(username, hash_password(password))
    except ValueError as e:
        return jsonify({"error": str(e)}), 409

    token = generate_token(user["id"], user["username"])
    return jsonify({"token": token, "username": user["username"]}), 201


@app.post("/api/auth/login")
def login():
    body = request.get_json(force=True) or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""

    user = data_store.find_user_by_username(username)
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"error": "invalid username or password"}), 401

    token = generate_token(user["id"], user["username"])
    return jsonify({"token": token, "username": user["username"]})


@app.get("/api/auth/me")
@require_auth
def me():
    return jsonify({"username": request.username})


# --- expenses (all require a logged-in user) ---


@app.get("/api/expenses")
@require_auth
def list_expenses():
    return jsonify(data_store.get_expenses(request.user_id))


@app.post("/api/expenses")
@require_auth
def create_expense():
    body = request.get_json(force=True) or {}

    amount = body.get("amount")
    description = (body.get("description") or "").strip()
    date = body.get("date")
    category = body.get("category")

    if amount is None or not description or not date:
        return jsonify({"error": "amount, description and date are required"}), 400

    if not category:
        try:
            category = categorize(description)
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 400

    expense = data_store.add_expense(request.user_id, amount, description, category, date)
    return jsonify(expense), 201


@app.delete("/api/expenses/<expense_id>")
@require_auth
def remove_expense(expense_id):
    deleted = data_store.delete_expense(request.user_id, expense_id)
    if not deleted:
        return jsonify({"error": "expense not found"}), 404
    return "", 204


@app.post("/api/upload")
@require_auth
def upload_statement():
    if "file" not in request.files:
        return jsonify({"error": "no file uploaded"}), 400

    file = request.files["file"]
    filename = (file.filename or "").lower()

    if filename.endswith(".csv"):
        transactions = parse_csv(file.read())
    elif filename.endswith(".pdf"):
        transactions = parse_pdf(file.read())
    else:
        return jsonify({"error": "only .csv and .pdf files are supported"}), 400

    if not transactions:
        return jsonify({"error": "couldn't find any transactions in that file"}), 422

    try:
        categories = categorize_batch([t["description"] for t in transactions])
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 400

    added = [
        data_store.add_expense(request.user_id, t["amount"], t["description"], category, t["date"])
        for t, category in zip(transactions, categories)
    ]

    return jsonify({"added": len(added), "expenses": added}), 201


@app.get("/api/expenses/export")
@require_auth
def export_expenses():
    expenses = sorted(data_store.get_expenses(request.user_id), key=lambda e: e["date"])

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["date", "description", "category", "amount"])
    for e in expenses:
        writer.writerow([e["date"], e["description"], e["category"], e["amount"]])

    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=finmate-expenses.csv"},
    )


@app.get("/api/summary")
@require_auth
def summary():
    return jsonify(build_summary(data_store.get_expenses(request.user_id)))


# --- budgets ---


@app.get("/api/budgets")
@require_auth
def list_budgets():
    return jsonify(data_store.get_budgets(request.user_id))


@app.put("/api/budgets")
@require_auth
def upsert_budget():
    body = request.get_json(force=True) or {}
    category = body.get("category")
    limit = body.get("limit")

    if category not in CATEGORIES or limit is None:
        return jsonify({"error": "a valid category and limit are required"}), 400

    budget = data_store.set_budget(request.user_id, category, round(float(limit), 2))
    return jsonify(budget)


@app.delete("/api/budgets/<category>")
@require_auth
def remove_budget(category):
    deleted = data_store.delete_budget(request.user_id, category)
    if not deleted:
        return jsonify({"error": "budget not found"}), 404
    return "", 204


# --- AI insights ---


@app.get("/api/insights")
@require_auth
def insights():
    try:
        text = generate_insights(data_store.get_expenses(request.user_id))
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"insights": text})


@app.post("/api/chat")
@require_auth
def chat():
    body = request.get_json(force=True) or {}
    question = (body.get("message") or "").strip()

    if not question:
        return jsonify({"error": "message is required"}), 400

    try:
        reply = answer_question(question, data_store.get_expenses(request.user_id))
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 400

    return jsonify({"reply": reply})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
