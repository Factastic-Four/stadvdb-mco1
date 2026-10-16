export type Filters = Record<string, string>

// One step of the drill path: the view the user drilled away from.
export type Crumb = {
  label: string | null
  level: string | null
  filters: Filters
}

export type Display = 'data' | 'map'

type Snapshot = {
  report: string | null
  display: Display
  level: string | null
  label: string | null
  filters: Filters
  trail: Crumb[]
}

const RESERVED = new Set(['report', 'level', 'here', 'trail', 'view'])

function readUrl(): Snapshot {
  const search = new URLSearchParams(window.location.search)
  const filters: Filters = {}
  for (const [name, value] of search) {
    if (!RESERVED.has(name) && value !== '') filters[name] = value
  }
  let trail: Crumb[] = []
  try {
    const parsed: unknown = JSON.parse(search.get('trail') ?? '[]')
    if (Array.isArray(parsed)) trail = parsed as Crumb[]
  } catch {
    trail = []
  }
  return {
    report: search.get('report'),
    display: search.get('view') === 'map' ? 'map' : 'data',
    level: search.get('level'),
    label: search.get('here'),
    filters,
    trail,
  }
}

function writeUrl(snapshot: Snapshot, push: boolean) {
  const search = new URLSearchParams()
  if (snapshot.report) search.set('report', snapshot.report)
  if (snapshot.display === 'map') search.set('view', 'map')
  if (snapshot.level) search.set('level', snapshot.level)
  for (const [name, value] of Object.entries(snapshot.filters)) search.set(name, value)
  if (snapshot.label) search.set('here', snapshot.label)
  if (snapshot.trail.length > 0) search.set('trail', JSON.stringify(snapshot.trail))
  const url = `${window.location.pathname}?${search.toString()}`
  if (push) window.history.pushState(null, '', url)
  else window.history.replaceState(null, '', url)
}

class ViewState {
  report = $state<string | null>(null)
  display = $state<Display>('data')
  level = $state<string | null>(null)
  label = $state<string | null>(null)
  filters = $state<Filters>({})
  trail = $state<Crumb[]>([])

  constructor() {
    this.restore(readUrl())
    window.addEventListener('popstate', () => this.restore(readUrl()))
  }

  private restore(snapshot: Snapshot) {
    this.report = snapshot.report
    this.display = snapshot.display
    this.level = snapshot.level
    this.label = snapshot.label
    this.filters = snapshot.filters
    this.trail = snapshot.trail
  }

  private commit(push: boolean) {
    writeUrl(
      {
        report: this.report,
        display: this.display,
        level: this.level,
        label: this.label,
        filters: $state.snapshot(this.filters),
        trail: $state.snapshot(this.trail),
      },
      push,
    )
  }

  selectReport(reportId: string) {
    if (reportId === this.report) return
    this.report = reportId
    this.display = 'data'
    this.level = null
    this.label = null
    this.filters = {}
    this.trail = []
    this.commit(true)
  }

  setDisplay(display: Display) {
    if (display === this.display) return
    this.display = display
    this.commit(true)
  }

  ensureReport(reportId: string) {
    if (this.report) return
    this.report = reportId
    this.commit(false)
  }

  // A filter set by hand applies to the whole drill path, so rolling up keeps it.
  setFilter(name: string, value: string | null) {
    const apply = (filters: Filters): Filters => {
      const next = { ...filters }
      if (value === null || value === '') delete next[name]
      else next[name] = value
      return next
    }
    this.filters = apply(this.filters)
    this.trail = this.trail.map((crumb) => ({ ...crumb, filters: apply(crumb.filters) }))
    this.commit(false)
  }

  dropFilters(names: string[], allowed: string[]) {
    const keep = (filters: Filters) =>
      Object.fromEntries(
        Object.entries(filters).filter(([name]) => !names.includes(name) && allowed.includes(name)),
      )
    this.filters = keep(this.filters)
    this.trail = this.trail.map((crumb) => ({ ...crumb, filters: keep(crumb.filters) }))
    this.commit(false)
  }

  resetFilters() {
    this.filters = {}
    this.label = null
    this.trail = []
    this.commit(true)
  }

  setLevel(level: string) {
    this.level = level
    this.label = null
    this.trail = []
    this.commit(true)
  }

  drill(label: string, level: string, added: Filters) {
    this.trail = [
      ...this.trail,
      { label: this.label, level: this.level, filters: $state.snapshot(this.filters) },
    ]
    this.level = level
    this.label = label
    this.filters = { ...this.filters, ...added }
    this.commit(true)
  }

  rollUpTo(index: number) {
    const crumb = this.trail[index]
    if (!crumb) return
    this.level = crumb.level
    this.label = crumb.label
    this.filters = { ...crumb.filters }
    this.trail = this.trail.slice(0, index)
    this.commit(true)
  }
}

export const view = new ViewState()
