import { useEffect, useState } from "react";

export type Mode = "light" | "dark" | "system";

export function applyMode(m: Mode) {
  const dark = m === "dark" || (m === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

export function useMode(): [Mode, (m: Mode) => void] {
  const [mode, setMode] = useState<Mode>((localStorage.getItem("theme") as Mode) || "light");
  useEffect(() => {
    applyMode(mode);
    localStorage.setItem("theme", mode);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const on = () => mode === "system" && applyMode("system");
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [mode]);
  return [mode, setMode];
}

/** True when the page is dark - re-renders when the class changes. */
export function useIsDark() {
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"));
  useEffect(() => {
    const o = new MutationObserver(() => setDark(document.documentElement.classList.contains("dark")));
    o.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => o.disconnect();
  }, []);
  return dark;
}
