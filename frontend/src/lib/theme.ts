import { useCallback, useEffect, useState } from "react";

export type Theme = "light" | "dark";
const KEY = "aiw-theme";

function current(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function useTheme(): { theme: Theme; toggle: () => void } {
  const [theme, setTheme] = useState<Theme>(current);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggle = useCallback(() => {
    setTheme((t) => {
      const next: Theme = t === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(KEY, next);
      } catch {
        // private mode wagera: theme sirf is session ke liye rahegi
      }
      return next;
    });
  }, []);

  return { theme, toggle };
}
