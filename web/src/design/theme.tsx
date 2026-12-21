import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Moon, Sun } from "lucide-react";
type Theme = "light" | "dark";
const ThemeContext = createContext<
  { theme: Theme; toggle: () => void } | undefined
>(undefined);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(() => {
    const saved = localStorage.getItem("rl-theme");
    if (saved === "light" || saved === "dark") return saved;
    return matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
  }, [theme]);
  useEffect(() => {
    const query = matchMedia("(prefers-color-scheme: dark)");
    const update = () => {
      if (!localStorage.getItem("rl-theme"))
        setTheme(query.matches ? "dark" : "light");
    };
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  function toggle() {
    const next = theme === "light" ? "dark" : "light";
    localStorage.setItem("rl-theme", next);
    setTheme(next);
  }
  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}
export function ThemeButton() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("Theme provider missing");
  const Icon = value.theme === "light" ? Moon : Sun;
  const label =
    value.theme === "light" ? "Switch to dark theme" : "Switch to light theme";
  return (
    <button
      className="icon-button"
      aria-label={label}
      title={label}
      onClick={value.toggle}
    >
      <Icon size={19} aria-hidden="true" />
    </button>
  );
}
