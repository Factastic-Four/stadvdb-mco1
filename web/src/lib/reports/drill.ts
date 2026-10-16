import type { Cell, ZoneOption } from '$lib/api/schemas'
import type { Filters } from '$lib/state/view.svelte'

export type RowRecord = Record<string, Cell>

export type DrillTarget = {
  label: string
  level: string
  filters: Filters
}

type DrillContext = {
  reportId: string
  level: string
  nextLevel: string | null
  row: RowRecord
  filters: Filters
  zones: ZoneOption[]
}

function lastDayOfMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate()
}

// The drilled period, narrowed to any date range the user already set.
function periodFilters(period: string, filters: Filters): Filters | null {
  const match = /^(\d{4})(?:-(\d{2}))?$/.exec(period)
  if (!match) return null
  const year = Number(match[1])
  const month = match[2] ? Number(match[2]) : null
  const start = month ? `${year}-${match[2]}-01` : `${year}-01-01`
  const end = month
    ? `${year}-${match[2]}-${String(lastDayOfMonth(year, month)).padStart(2, '0')}`
    : `${year}-12-31`
  const dateFrom = filters.date_from && filters.date_from > start ? filters.date_from : start
  const dateTo = filters.date_to && filters.date_to < end ? filters.date_to : end
  if (dateFrom > dateTo) return null
  return { date_from: dateFrom, date_to: dateTo }
}

function zoneId(name: string, borough: string | undefined, zones: ZoneOption[]): string | null {
  const match =
    zones.find((zone) => zone.label === name && (!borough || zone.borough === borough)) ??
    zones.find((zone) => zone.label === name)
  return match ? String(match.id) : null
}

export function drillTarget(context: DrillContext): DrillTarget | null {
  const { reportId, level, nextLevel, row, filters, zones } = context
  if (!nextLevel) return null

  switch (reportId) {
    case 'drilldown': {
      const label = String(row.label)
      if (level === 'borough') return { label, level: nextLevel, filters: { borough: label } }
      if (level === 'zone') {
        const id = zoneId(label, filters.borough, zones)
        return id ? { label, level: nextLevel, filters: { zone: id } } : null
      }
      return null
    }
    case 'pivot': {
      const label = String(row.label)
      return level === 'borough' ? { label, level: nextLevel, filters: { borough: label } } : null
    }
    case 'rollup': {
      if (row.row_type !== level) return null
      const label = String(row.label)
      const period = periodFilters(label, filters)
      return period ? { label, level: nextLevel, filters: period } : null
    }
    case 'rate_share': {
      const borough = String(row.borough)
      const period = periodFilters(String(row.period), filters)
      if (!period) return null
      return { label: `${borough} ${row.period}`, level: nextLevel, filters: { borough, ...period } }
    }
    default:
      return null
  }
}
