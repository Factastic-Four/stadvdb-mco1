const STORAGE_KEY = 'mco1-sql-sheet-width'

export const DEFAULT_SHEET_WIDTH = 672
export const MIN_SHEET_WIDTH = 360
export const KEY_STEP = 32

function readStored(): number {
  try {
    const saved = Number(localStorage.getItem(STORAGE_KEY))
    return Number.isFinite(saved) && saved >= MIN_SHEET_WIDTH ? saved : DEFAULT_SHEET_WIDTH
  } catch {
    return DEFAULT_SHEET_WIDTH
  }
}

const clamp = (width: number) => Math.min(Math.max(width, MIN_SHEET_WIDTH), window.innerWidth)

class SheetWidth {
  value = $state(readStored())

  set(width: number) {
    this.value = clamp(width)
  }

  reset() {
    this.set(DEFAULT_SHEET_WIDTH)
    this.save()
  }

  save() {
    try {
      localStorage.setItem(STORAGE_KEY, String(Math.round(this.value)))
    } catch {
      return
    }
  }
}

export const sheetWidth = new SheetWidth()
