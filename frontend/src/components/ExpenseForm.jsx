import { useState } from "react";
import { addExpense } from "../api/client";

const today = () => new Date().toISOString().slice(0, 10);

export default function ExpenseForm({ categories, onAdded }) {
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [date, setDate] = useState(today());
  const [category, setCategory] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const expense = await addExpense({
        amount: Number(amount),
        description,
        date,
        category: category || undefined,
      });
      onAdded(expense);
      setAmount("");
      setDescription("");
      setCategory("");
    } catch (err) {
      setError(err.response?.data?.error || "Failed to add expense");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="card expense-form" onSubmit={handleSubmit}>
      <h2>➕ Add Expense</h2>

      <div className="field">
        <label>Description</label>
        <input
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="e.g. Uber ride to airport, Starbucks latte"
          required
        />
      </div>

      <div className="field-row">
        <div className="field">
          <label>Amount ($)</label>
          <input
            type="number"
            step="0.01"
            min="0"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="0.00"
            required
          />
        </div>

        <div className="field">
          <label>Date</label>
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            required
          />
        </div>
      </div>

      <div className="field">
        <label>Category (Leave blank to AI auto-tag)</label>
        <select value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">✨ Auto-categorize with AI</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="error">{error}</p>}

      <button type="submit" disabled={submitting}>
        {submitting ? "⚡ Categorizing & Saving..." : "Add Expense"}
      </button>
    </form>
  );
}
