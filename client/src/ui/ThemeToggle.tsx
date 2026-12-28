import { useEffect, useState } from "react"
import { applyTheme, getThemePref, subscribeSystemTheme, type ThemePref } from "../theme"

const OPTIONS: { id: ThemePref; label: string }[] = [
  { id: "system", label: "System" },
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
]

export function ThemeToggle() {
  const [pref, setPref] = useState<ThemePref>(() => getThemePref())

  useEffect(() => subscribeSystemTheme(() => setPref(getThemePref())), [])

  function choose(next: ThemePref) {
    applyTheme(next)
    setPref(next)
  }

  return (
    <fieldset className="theme-toggle">
      <legend>Theme</legend>
      <div className="theme-options" role="radiogroup" aria-label="Theme">
        {OPTIONS.map((option) => (
          <button
            key={option.id}
            type="button"
            role="radio"
            aria-checked={pref === option.id}
            className={pref === option.id ? "is-active" : ""}
            onClick={() => choose(option.id)}
          >
            {option.label}
          </button>
        ))}
      </div>
    </fieldset>
  )
}
