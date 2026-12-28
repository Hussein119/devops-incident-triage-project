export type ThemePref = "system" | "light" | "dark"
export type ResolvedTheme = "light" | "dark"

const KEY = "triage-theme"

export function getThemePref(): ThemePref {
  try {
    const stored = localStorage.getItem(KEY)
    if (stored === "light" || stored === "dark" || stored === "system") return stored
  } catch {
    /* ignore private-mode storage failures */
  }
  return "system"
}

export function resolveTheme(pref: ThemePref): ResolvedTheme {
  if (pref === "light" || pref === "dark") return pref
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"
}

export function applyTheme(pref: ThemePref = getThemePref()) {
  const resolved = resolveTheme(pref)
  const root = document.documentElement
  root.dataset.theme = resolved
  root.dataset.themePref = pref
  root.style.colorScheme = resolved
  root.style.background = resolved === "dark" ? "#0e1418" : "#f4f6f8"
  root.style.color = resolved === "dark" ? "#e7eef1" : "#12181f"
  try {
    localStorage.setItem(KEY, pref)
  } catch {
    /* ignore private-mode storage failures */
  }
}

export function subscribeSystemTheme(onChange: () => void) {
  const media = window.matchMedia("(prefers-color-scheme: dark)")
  const handler = () => {
    if (getThemePref() === "system") applyTheme("system")
    onChange()
  }
  media.addEventListener("change", handler)
  return () => media.removeEventListener("change", handler)
}
