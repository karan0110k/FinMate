import { createContext, useContext, useEffect, useState } from "react";
import { login as apiLogin, signup as apiSignup } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [username, setUsername] = useState(() => localStorage.getItem("username"));
  const [token, setToken] = useState(() => localStorage.getItem("token"));

  useEffect(() => {
    token ? localStorage.setItem("token", token) : localStorage.removeItem("token");
  }, [token]);

  useEffect(() => {
    username
      ? localStorage.setItem("username", username)
      : localStorage.removeItem("username");
  }, [username]);

  const login = async (u, p) => {
    const data = await apiLogin(u, p);
    setToken(data.token);
    setUsername(data.username);
  };

  const signup = async (u, p) => {
    const data = await apiSignup(u, p);
    setToken(data.token);
    setUsername(data.username);
  };

  const logout = () => {
    setToken(null);
    setUsername(null);
  };

  return (
    <AuthContext.Provider value={{ username, token, login, signup, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
