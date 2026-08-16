import { useState } from "react";
import { getInsights } from "../api/client";

export default function InsightsCard() {
  const [insights, setInsights] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleGenerate = async () => {
    setLoading(true);
    setError("");
    try {
      const { insights: text } = await getInsights();
      setInsights(text);
    } catch (err) {
      setError(err.response?.data?.error || "Couldn't generate insights");
    } finally {
      setLoading(false);
    }
  };

  const lines = insights
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);

  return (
    <div className="card insights-card">
      <h2>💡 Generate Spending Insights</h2>

      <div className="insights-content-box">
        {lines.length === 0 && !loading && (
          <p className="muted">
            Generate automated 30-day comparative spending analysis.
          </p>
        )}
        {error && <p className="error">{error}</p>}

        {lines.length > 0 && (
          <ul className="insights-list">
            {lines.map((line, i) => (
              <li key={i}>{line.replace(/^-\s*/, "")}</li>
            ))}
          </ul>
        )}
      </div>

      <button className="secondary-btn" onClick={handleGenerate} disabled={loading}>
        {loading ? "⚡ Analyzing 30-Day Trends..." : "✨ Generate Spending Insights"}
      </button>
    </div>
  );
}
