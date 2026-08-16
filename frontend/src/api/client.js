import axios from "axios";

const baseURL = import.meta.env.VITE_API_URL || "http://localhost:5001/api";

const client = axios.create({ baseURL });

client.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem("token");
      localStorage.removeItem("username");
      window.location.reload();
    }
    return Promise.reject(error);
  }
);

export const signup = (username, password) =>
  client.post("/auth/signup", { username, password }).then((r) => r.data);

export const login = (username, password) =>
  client.post("/auth/login", { username, password }).then((r) => r.data);

export const getExpenses = () => client.get("/expenses").then((r) => r.data);

export const addExpense = (expense) =>
  client.post("/expenses", expense).then((r) => r.data);

export const deleteExpense = (id) => client.delete(`/expenses/${id}`);

export const getSummary = () => client.get("/summary").then((r) => r.data);

export const getCategories = () => client.get("/categories").then((r) => r.data);

export const askChat = (message) =>
  client.post("/chat", { message }).then((r) => r.data);

export const uploadStatement = (file) => {
  const formData = new FormData();
  formData.append("file", file);
  return client.post("/upload", formData).then((r) => r.data);
};

export const exportExpensesCsv = () =>
  client.get("/expenses/export", { responseType: "blob" }).then((r) => r.data);

export const getBudgets = () => client.get("/budgets").then((r) => r.data);

export const setBudget = (category, limit) =>
  client.put("/budgets", { category, limit }).then((r) => r.data);

export const getInsights = () => client.get("/insights").then((r) => r.data);
