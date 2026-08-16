import { useEffect, useState } from "react";
import { getExpenses, getSummary, getCategories } from "./api/client";
import { useAuth } from "./context/AuthContext";
import AuthPage from "./components/AuthPage";
import ThemeToggle from "./components/ThemeToggle";
import FileUpload from "./components/FileUpload";
import ExpenseForm from "./components/ExpenseForm";
import ExpenseList from "./components/ExpenseList";
import CategoryPieChart from "./components/CategoryPieChart";
import MonthlyTrendChart from "./components/MonthlyTrendChart";
import BudgetTracker from "./components/BudgetTracker";
import InsightsCard from "./components/InsightsCard";
import ChatAssistant from "./components/ChatAssistant";
import "./App.css";

const emptySummary = {
  total: 0,
  by_category: [],
  by_month: [],
  current_month_by_category: [],
};

export default function App() {
  const { username, logout } = useAuth();
  const [expenses, setExpenses] = useState([]);
  const [summary, setSummary] = useState(emptySummary);
  const [categories, setCategories] = useState([]);

  const refreshSummary = async () => {
    setSummary(await getSummary());
  };

  useEffect(() => {
    if (!username) return;
    getExpenses().then(setExpenses);
    getCategories().then(setCategories);
    refreshSummary();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [username]);

  if (!username) {
    return <AuthPage />;
  }

  const handleAdded = (expense) => {
    setExpenses((prev) => [...prev, expense]);
    refreshSummary();
  };

  const handleDeleted = (id) => {
    setExpenses((prev) => prev.filter((e) => e.id !== id));
    refreshSummary();
  };

  const handleImported = async () => {
    setExpenses(await getExpenses());
    refreshSummary();
  };

  const avgExpense = expenses.length > 0 ? (summary.total / expenses.length).toFixed(2) : "0.00";

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand-title">
          <span className="brand-icon">💳</span>
          <div>
            <h1>FinMate</h1>
            <p className="subtitle">AI-Powered Personal Finance & Expense Manager</p>
          </div>
        </div>
        <div className="header-right">
          <ThemeToggle />
          <span className="username-pill">👤 {username}</span>
          <button className="logout-btn" onClick={logout}>
            Log out
          </button>
        </div>
      </header>

      {/* Executive Financial Summary Grid */}
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon">💰</div>
          <div className="stat-info">
            <div className="stat-label">Total Outflow</div>
            <div className="stat-value">${summary.total.toFixed(2)}</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon accent">🧾</div>
          <div className="stat-info">
            <div className="stat-label">Transactions</div>
            <div className="stat-value">{expenses.length}</div>
          </div>
        </div>

        <div className="stat-card">
          <div className="stat-icon success">📈</div>
          <div className="stat-info">
            <div className="stat-label">Avg Transaction</div>
            <div className="stat-value">${avgExpense}</div>
          </div>
        </div>
      </div>

      {/* Main Actions & Category Overview */}
      <main className="app-grid">
        <div className="column">
          <ExpenseForm categories={categories} onAdded={handleAdded} />
          <FileUpload onImported={handleImported} />
        </div>

        <div className="column">
          <CategoryPieChart data={summary.by_category} />
          <BudgetTracker
            categories={categories}
            currentMonthByCategory={summary.current_month_by_category}
          />
        </div>
      </main>

      {/* AI Financial Intelligence Hub - Equal Height Side-by-Side Cards with Internal Scroll */}
      <div className="ai-grid">
        <ChatAssistant />
        <InsightsCard />
      </div>

      {/* Monthly Trends Chart */}
      <div className="full-width">
        <MonthlyTrendChart data={summary.by_month} />
      </div>

      {/* Expense History Table */}
      <div className="full-width">
        <ExpenseList expenses={expenses} onDeleted={handleDeleted} />
      </div>
    </div>
  );
}
