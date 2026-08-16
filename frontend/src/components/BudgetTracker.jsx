import { useEffect, useState } from "react";
import { getBudgets, setBudget } from "../api/client";

export default function BudgetTracker({ categories, currentMonthByCategory }) {
  const [budgets, setBudgets] = useState([]);
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getBudgets().then(setBudgets);
  }, []);

  const spendFor = (cat) =>
    currentMonthByCategory.find((c) => c.category === cat)?.total || 0;

  const handleSave = async (e) => {
    e.preventDefault();
    if (!category || !limit) return;

    setSaving(true);
    try {
      const saved = await setBudget(category, Number(limit));
      setBudgets((prev) => [...prev.filter((b) => b.category !== saved.category), saved]);
      setCategory("");
      setLimit("");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="card">
      <h2>🎯 Monthly Category Budgets</h2>

      {budgets.length === 0 ? (
        <p className="muted">No monthly budgets configured yet. Set spending targets for your categories below.</p>
      ) : (
        budgets.map((b) => {
          const spent = spendFor(b.category);
          const pct = Math.min(100, (spent / b.limit) * 100);
          const status = spent >= b.limit ? "over" : pct >= 80 ? "warn" : "";
          const statusText = spent >= b.limit ? "⚠️ Over Budget!" : pct >= 80 ? "⚡ Near Limit" : "✅ On Track";

          return (
            <div className="budget-item" key={b.category}>
              <div className="budget-item-header">
                <span>
                  <strong>{b.category}</strong> <span style={{ fontSize: "12px", opacity: 0.8 }}>({statusText})</span>
                </span>
                <span>
                  ${spent.toFixed(2)} / ${b.limit.toFixed(2)}
                </span>
              </div>
              <div className="budget-bar-track">
                <div className={`budget-bar-fill ${status}`} style={{ width: `${pct}%` }} />
              </div>
            </div>
          );
        })
      )}

      <form className="budget-form-row" onSubmit={handleSave}>
        <select value={category} onChange={(e) => setCategory(e.target.value)} required>
          <option value="">Select Category</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <input
          type="number"
          min="0"
          step="1"
          placeholder="Monthly Limit ($)"
          value={limit}
          onChange={(e) => setLimit(e.target.value)}
          required
        />
        <button type="submit" disabled={saving}>
          {saving ? "Saving..." : "Set Limit"}
        </button>
      </form>
    </div>
  );
}
