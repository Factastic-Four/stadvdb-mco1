import type { ReportResponse } from '$lib/api/schemas'
import { columnSpec, formatCell, type ReportPresentation } from '$lib/reports/catalog'

const ROW_TYPE_LABELS: Record<string, string> = {
  grand_total: 'Grand total',
  year_total: 'Year subtotal',
  month_total: 'Month subtotal',
  borough_total: 'Borough subtotal',
  daytype_total: 'Day type subtotal',
}

// Every row the API returned, with plain headers. Subtotal rows keep a
// "Row" column so they are not mistaken for detail rows outside the app.
export function exportTable(
  data: ReportResponse,
  presentation: ReportPresentation,
  format: 'raw' | 'display',
): { headers: string[]; rows: string[][] } {
  const hasRowType = data.columns.includes('row_type')
  const columns = data.columns
    .map((name, index) => ({ name, index, spec: columnSpec(presentation, name) }))
    .filter((column) => !column.spec.hidden)
  const headers = [...(hasRowType ? ['Row'] : []), ...columns.map((column) => column.spec.label)]
  const rows = data.rows.map((cells) => {
    const rowType = hasRowType ? String(cells[data.columns.indexOf('row_type')]) : null
    const values = columns.map((column) => {
      const value = cells[column.index]
      if (value === null) return ''
      if (format === 'raw') return String(value)
      const cellFormat = column.name === 'label' && data.level === 'hour' ? 'hour' : column.spec.format
      return formatCell(value, cellFormat)
    })
    return rowType === null ? values : [ROW_TYPE_LABELS[rowType] ?? 'Detail', ...values]
  })
  return { headers, rows }
}
