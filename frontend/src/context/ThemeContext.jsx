import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getToken } from "../api/client";

const Ctx = createContext(null);
export const useTheme = () => useContext(Ctx);

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(() => localStorage.getItem("ip_theme") || "light");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("ip_theme", theme);
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      if (getToken()) {
        api.patch("/api/auth/theme", { theme: next }).catch(() => {});
      }
      return next;
    });
  }, []);

  return <Ctx.Provider value={{ theme, setTheme, toggle, isDark: theme === "dark" }}>{children}</Ctx.Provider>;
}
