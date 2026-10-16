export const THEMES = [
  { id: 'rose-pine', label: 'Rosé Pine', mode: 'dark' },
  { id: 'rose-pine-moon', label: 'Rosé Pine Moon', mode: 'dark' },
  { id: 'rose-pine-dawn', label: 'Rosé Pine Dawn', mode: 'light' },
  { id: 'catppuccin-mocha', label: 'Catppuccin Mocha', mode: 'dark' },
  { id: 'catppuccin-latte', label: 'Catppuccin Latte', mode: 'light' },
  { id: 'tokyo-night', label: 'Tokyo Night', mode: 'dark' },
  { id: 'gruvbox-dark', label: 'Gruvbox Dark', mode: 'dark' },
  { id: 'nord', label: 'Nord', mode: 'dark' },
] as const

export type ThemeId = (typeof THEMES)[number]['id']
export type ThemePreference = ThemeId | 'system'

const STORAGE_KEY = 'mco1-theme'
const lightQuery = window.matchMedia('(prefers-color-scheme: light)')

function readPreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved && (saved === 'system' || THEMES.some((theme) => theme.id === saved))) {
      return saved as ThemePreference
    }
  } catch {
    // storage can be blocked; the default still works
  }
  return 'system'
}

function resolve(preference: ThemePreference): ThemeId {
  if (preference !== 'system') return preference
  return lightQuery.matches ? 'rose-pine-dawn' : 'rose-pine'
}

class ThemeState {
  preference = $state<ThemePreference>(readPreference())
  systemLight = $state(lightQuery.matches)
  current = $derived.by(() => {
    void this.systemLight
    return resolve(this.preference)
  })
  mode = $derived(THEMES.find((theme) => theme.id === this.current)?.mode ?? 'dark')

  constructor() {
    lightQuery.addEventListener('change', (event) => {
      this.systemLight = event.matches
    })
    $effect.root(() => {
      $effect(() => {
        document.documentElement.dataset.theme = this.current
        document.documentElement.dataset.mode = this.mode
      })
    })
  }

  choose(preference: ThemePreference) {
    this.preference = preference
    try {
      localStorage.setItem(STORAGE_KEY, preference)
    } catch {
      // not saved, but applied for this visit
    }
  }
}

export const theme = new ThemeState()
