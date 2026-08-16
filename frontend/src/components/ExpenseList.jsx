import { deleteExpense, exportExpensesCsv } from "../api/client";

export default function ExpenseList({ expenses, onDeleted }) {
  const sorted = [...expenses].sort((a, b) => (a.date < b.date ? 1 : -1));

  const handleDelete = async (id) => {
    await deleteExpense(id);
    onDeleted(id);
  };

  const handleExport = async () => {
    const blob = await exportExpensesCsv();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "finmate-expenses.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="card">
      <div className="card-header-row">
        <h2>📋 Transactions History ({sorted.length})</h2>
        {sorted.length > 0 && (
          <button className="export-btn" onClick={handleExport}>
            📥 Export CSV
          </button>
        )}
      </div>

      {sorted.length === 0 ? (
        <p className="muted">No expenses recorded yet. Add your first transaction above or import a statement.</p>
      ) : (
        <div className="table-wrapper">
          <table className="expense-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Description</th>
                <th>Category</th>
                <th>Amount</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((e) => (
                <tr key={e.id}>
                  <td>{e.date}</td>
                  <td style={{ fontWeight: 600 }}>{e.description}</td>
                  <td>
                    <span className={`badge ${e.category}`}>{e.category}</span>
                  </td>
                  <td style={{ fontWeight: 700 }}>${e.amount.toFixed(2)}</td>
                  <td>
                    <button className="link-btn" onClick={() => handleDelete(e.id)}>
                      🗑️ Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
