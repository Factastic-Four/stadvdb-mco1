import type { Cell } from '$lib/api/schemas'

export type ColumnFormat = 'text' | 'count' | 'money' | 'percent' | 'hour'

export type ColumnSpec = {
  label: string
  format: ColumnFormat
  hidden?: boolean
}

export type ReportPresentation = {
  title: string
  question: string
  operationNote: string
  levels: Record<string, { label: string; plural: string }>
  columns: Record<string, ColumnSpec>
  // The row_type of a detail row. Other row types are subtotals.
  detailRowType?: (level: string) => string
}

const HOUR_COLUMNS = Object.fromEntries(
  Array.from({ length: 24 }, (_, hour) => [
    `h${String(hour).padStart(2, '0')}`,
    { label: `${String(hour).padStart(2, '0')}:00`, format: 'count' as const },
  ]),
)

export const REPORT_PRESENTATION: Record<string, ReportPresentation> = {
  drilldown: {
    title: 'Fares and tips by place',
    question: 'Where do trips start, what do they cost, and how well do riders tip?',
    operationNote: 'Click a row to drill down from borough to zone to pickup hour.',
    levels: {
      borough: { label: 'Borough', plural: 'boroughs' },
      zone: { label: 'Zone', plural: 'zones' },
      hour: { label: 'Pickup hour', plural: 'hours' },
    },
    columns: {
      label: { label: 'Place', format: 'text' },
      location_key: { label: 'Location ID', format: 'text', hidden: true },
      trips: { label: 'Trips', format: 'count' },
      avg_fare: { label: 'Average fare', format: 'money' },
      tip_pct: { label: 'Tip rate', format: 'percent' },
    },
  },
  pivot: {
    title: 'Busy hours by pickup place',
    question: 'Which places are busy at which hours of the day?',
    operationNote: 'Hours are pivoted into columns. Click a borough to see its zones.',
    levels: {
      zone: { label: 'Zone', plural: 'zones' },
      borough: { label: 'Borough', plural: 'boroughs' },
    },
    columns: {
      label: { label: 'Place', format: 'text' },
      location_key: { label: 'Location ID', format: 'text', hidden: true },
      ...HOUR_COLUMNS,
      total: { label: 'All hours', format: 'count' },
    },
  },
  rollup: {
    title: 'Revenue over time',
    question: 'How much revenue and how many trips per period, with subtotals?',
    operationNote: 'Days roll up into months and months into the year, with subtotal rows.',
    levels: {
      year: { label: 'Year', plural: 'years' },
      month: { label: 'Month', plural: 'months' },
      day: { label: 'Day', plural: 'days' },
    },
    columns: {
      row_type: { label: 'Row', format: 'text', hidden: true },
      label: { label: 'Period', format: 'text' },
      trips: { label: 'Trips', format: 'count' },
      revenue: { label: 'Revenue', format: 'money' },
    },
    detailRowType: (level) => level,
  },
  cardtip: {
    title: 'Card tipping, weekdays and weekends',
    question: 'How well do card riders tip in each borough, on weekdays against weekends?',
    operationNote:
      'Sliced to credit-card trips, diced by borough and dates, with CUBE subtotals.',
    levels: {
      borough_daytype: { label: 'Borough × days', plural: 'boroughs' },
    },
    columns: {
      row_type: { label: 'Row', format: 'text', hidden: true },
      borough: { label: 'Borough', format: 'text' },
      day_type: { label: 'Days', format: 'text' },
      trips: { label: 'Card trips', format: 'count' },
      tips: { label: 'Tips', format: 'money' },
      tip_pct: { label: 'Tip rate', format: 'percent' },
    },
    detailRowType: () => 'borough_daytype',
  },
  rate_share: {
    title: 'Fare rate mix by borough',
    question: 'Within each borough and period, what share of trips uses each fare rate?',
    operationNote: 'Shares come from a window function over each borough and period.',
    levels: {
      year: { label: 'Year', plural: 'years' },
      month: { label: 'Month', plural: 'months' },
    },
    columns: {
      borough: { label: 'Borough', format: 'text' },
      period: { label: 'Period', format: 'text' },
      rate_code: { label: 'Fare rate', format: 'text' },
      trips: { label: 'Trips', format: 'count' },
      share: { label: 'Share of trips', format: 'percent' },
      avg_fare: { label: 'Average fare', format: 'money' },
    },
  },
}

export const FILTER_LABELS: Record<string, string> = {
  date_from: 'Pickup from',
  date_to: 'Pickup to',
  borough: 'Borough',
  zone: 'Pickup zone',
  payment_type: 'Payment method',
  vendor: 'Meter company',
  rate_code: 'Fare rate',
  taxi_type: 'Taxi type',
}

const OPERATION_TONES: [string, string][] = [
  ['drill', 'var(--iris)'],
  ['pivot', 'var(--foam)'],
  ['roll', 'var(--rose)'],
  ['slice', 'var(--iris)'],
  ['dice', 'var(--foam)'],
]

export function operationTone(operation: string): string {
  const name = operation.toLowerCase()
  return OPERATION_TONES.find(([prefix]) => name.startsWith(prefix))?.[1] ?? 'var(--subtle)'
}

export function presentationFor(reportId: string, title: string): ReportPresentation {
  return (
    REPORT_PRESENTATION[reportId] ?? {
      title,
      question: '',
      operationNote: '',
      levels: {},
      columns: {},
    }
  )
}

export function columnSpec(presentation: ReportPresentation, column: string): ColumnSpec {
  return presentation.columns[column] ?? { label: column.replaceAll('_', ' '), format: 'text' }
}

export function levelLabel(presentation: ReportPresentation, level: string): string {
  return presentation.levels[level]?.label ?? level.replaceAll('_', ' ')
}

const countFormat = new Intl.NumberFormat('en-US')
const moneyFormat = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 2,
})
const compactMoneyFormat = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  notation: 'compact',
  maximumFractionDigits: 1,
})

export function formatCell(value: Cell, format: ColumnFormat): string {
  if (value === null) return '–'
  if (typeof value === 'string') return value
  switch (format) {
    case 'count':
      return countFormat.format(value)
    case 'money':
      return moneyFormat.format(value)
    case 'percent':
      return `${value.toFixed(2)}%`
    case 'hour':
      return `${String(value).padStart(2, '0')}:00`
    default:
      return String(value)
  }
}

export function formatCompactMoney(value: number): string {
  return compactMoneyFormat.format(value)
}

export function isNumericFormat(format: ColumnFormat): boolean {
  return format === 'count' || format === 'money' || format === 'percent'
}
