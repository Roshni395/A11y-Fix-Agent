import { Moon, Sun } from "lucide-react";
import { useState } from "react";

export default function ThemeToggle() {
  // index.html has already applied the saved or preferred theme.
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  const Icon = dark ? Sun : Moon;

  function toggle() {
    document.documentElement.classList.toggle("dark", !dark);
    try {
      localStorage.setItem("theme", dark ? "light" : "dark");
    } catch {
      // Storage can be turned off; the theme still changes for this visit.
    }
    setDark(!dark);
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={dark}
      aria-label="Dark mode"
      className="grid size-10 place-items-center rounded-xl border border-field bg-card hover:bg-subtle"
    >
      <Icon aria-hidden="true" className="size-5" />
    </button>
  );
}
