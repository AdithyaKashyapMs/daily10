"use client";

// Light, dark or follow the device. Stored per device; applied before first paint by the
// inline script in app/layout.tsx (THEME_SCRIPT), so pages never flash white at night.

import { useEffect, useState } from "react";

export type ThemeChoice = "system" | "light" | "dark";
const KEY = "daily10.theme";
const EVENT = "daily10:theme";

export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${KEY}")||"system";var d=t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}})()`;

function systemDark() {
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

export function readTheme(): ThemeChoice {
  try {
    const t = localStorage.getItem(KEY);
    return t === "light" || t === "dark" ? t : "system";
  } catch {
    return "system";
  }
}

function apply(choice: ThemeChoice) {
  const dark = choice === "dark" || (choice === "system" && systemDark());
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

export function setTheme(choice: ThemeChoice) {
  try {
    if (choice === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, choice);
  } catch {}
  apply(choice);
  window.dispatchEvent(new Event(EVENT));
}

/** The stored choice and whether the page is dark right now; follows the device when "system". */
export function useTheme(): { choice: ThemeChoice; dark: boolean } {
  const [state, setState] = useState<{ choice: ThemeChoice; dark: boolean }>({ choice: "system", dark: false });
  useEffect(() => {
    const sync = () => setState({ choice: readTheme(), dark: document.documentElement.dataset.theme === "dark" });
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystem = () => {
      if (readTheme() === "system") apply("system");
      sync();
    };
    sync();
    window.addEventListener(EVENT, sync);
    media.addEventListener("change", onSystem);
    return () => {
      window.removeEventListener(EVENT, sync);
      media.removeEventListener("change", onSystem);
    };
  }, []);
  return state;
}
