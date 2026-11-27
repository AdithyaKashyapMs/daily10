"use client";

import Icon from "@/components/Icon";
import { setTheme, useTheme, type ThemeChoice } from "@/lib/theme";

/** Moon/sun button for the top bar: flips between light and dark. */
export function ThemeButton() {
  const { dark } = useTheme();
  return (
    <button type="button" onClick={() => setTheme(dark ? "light" : "dark")} title={dark ? "Light mode" : "Dark mode"}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"} className="rounded-lg p-2 text-ink-soft hover:bg-paper hover:text-ink">
      <Icon name={dark ? "sun" : "moon"} size={18} />
    </button>
  );
}

const CHOICES: { id: ThemeChoice; label: string }[] = [
  { id: "system", label: "Same as my phone" },
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
];

/** Full choice for settings pages. */
export default function ThemePicker() {
  const { choice } = useTheme();
  return (
    <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Appearance">
      {CHOICES.map((c) => (
        <button key={c.id} type="button" role="radio" aria-checked={choice === c.id} aria-selected={choice === c.id}
          onClick={() => setTheme(c.id)} className="tab">
          {c.label}
        </button>
      ))}
    </div>
  );
}
