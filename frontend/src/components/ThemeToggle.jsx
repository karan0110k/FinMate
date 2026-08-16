import { useTheme } from "../context/ThemeContext";

export default function ThemeToggle({ floating }) {
  const { theme, toggleTheme } = useTheme();

  return (
    <button
      type="button"
      className={floating ? "theme-toggle-floating" : "theme-toggle"}
      onClick={toggleTheme}
      aria-label="Toggle dark mode"
    >
      {theme === "light" ? "🌙" : "☀️"}
    </button>
  );
}
