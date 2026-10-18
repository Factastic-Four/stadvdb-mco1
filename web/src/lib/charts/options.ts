import type { ReportResponse } from '$lib/api/schemas'
import { formatCell } from '$lib/reports/catalog'
import type { RowRecord } from '$lib/reports/drill'
import type { ChartOption } from './echarts'
import type { ChartTheme } from './theme'

export type LegendItem = {
  key: string
  label: string
  display: string
  share: number
  color: string
  index?: number
  series?: string
}

export type ChartLegendSpec = {
  title: string
  mode: 'category' | 'series'
  items: LegendItem[]
}

export type ChartSpec = {
  option: ChartOption
  legend: ChartLegendSpec | null
  // The table row behind each clicked category, for drilling from the chart.
  rowAt: (categoryIndex: number) => RowRecord | null
  note: string | null
}

const TOP_PLACES = 20
const LEGEND_ROWS = 10
const TOP_HEATMAP_PLACES = 15

// Axis labels use the 10px code font: about 6.2px per character, 16px per line.
const LABEL_CHARACTER_PX = 6.2
const LABEL_LINE_PX = 16
// Longer labels are cut with an ellipsis (the tooltip still shows them in
// full), at most a quarter of the chart height so the bars keep their room.
const LABEL_MAX_PX = 96
const LABEL_MIN_PX = 40
// Room the value axes take on the sides of the plot.
const VALUE_AXES_PX = 96

export type ChartSize = { width: number; height: number }

const DEFAULT_CHART_SIZE: ChartSize = { width: 800, height: 400 }
// Below this height the value axes get fewer ticks so their labels keep apart.
const SHORT_CHART_PX = 320
const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function toRecords(data: ReportResponse): RowRecord[] {
  return data.rows.map((cells) => Object.fromEntries(data.columns.map((name, index) => [name, cells[index]])))
}

function numberOf(value: unknown): number {
  return typeof value === 'number' ? value : 0
}

function titleCase(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1)
}

function hourLabel(hour: number): string {
  return `${String(hour).padStart(2, '0')}:00`
}

function base(theme: ChartTheme): ChartOption {
  return {
    animationDuration: 400,
    color: theme.series,
    textStyle: { fontFamily: theme.fontBody, color: theme.text },
    grid: { left: 8, right: 8, top: 64, bottom: 8, outerBoundsMode: 'same', outerBoundsContain: 'all' },
    legend: legend(theme),
  }
}

function legend(theme: ChartTheme) {
  return {
    top: 0,
    left: 'center',
    icon: 'roundRect',
    itemWidth: 10,
    itemHeight: 10,
    textStyle: { color: theme.subtle, fontFamily: theme.fontCode, fontSize: 11 },
  }
}

function axisText(theme: ChartTheme) {
  return { color: theme.subtle, fontFamily: theme.fontCode, fontSize: 10 }
}

export function tooltip(theme: ChartTheme, options: Record<string, unknown>) {
  return {
    backgroundColor: theme.overlay,
    borderColor: theme.border,
    borderWidth: 1,
    borderRadius: 4,
    padding: [8, 12],
    textStyle: { color: theme.text, fontFamily: theme.fontCode, fontSize: 11 },
    extraCssText: 'box-shadow: 0 16px 32px -12px rgb(0 0 0 / 0.45);',
    ...options,
  }
}

function categorySlot(count: number, width: number): number {
  return Math.max(1, width - VALUE_AXES_PX) / Math.max(1, count)
}

// Labels stay flat when they fit their slot, tilt to 45 degrees when the tilted
// lines are still a line apart, and stand upright otherwise. When even upright
// lines do not fit, only every n-th label is shown so they keep a line apart.
// Within one year the axis drops the year ("2025-03-05" reads "Mar 5"); the
// tooltip and the table keep the full date.
function periodLabel(labels: string[]): ((label: string) => string) | undefined {
  const years = new Set(labels.map((label) => label.slice(0, 4)))
  if (years.size !== 1 || !labels.every((label) => /^\d{4}-\d{2}(-\d{2})?$/.test(label))) return undefined
  return (label: string) => {
    const [, month, day] = label.split('-')
    const name = MONTH_NAMES[Number(month) - 1]
    return day ? `${name} ${Number(day)}` : name
  }
}

function labelLayout(labels: string[], size: ChartSize) {
  const fullLength = Math.max(0, ...labels.map((label) => label.length)) * LABEL_CHARACTER_PX
  const slot = categorySlot(labels.length, size.width)
  if (fullLength + 8 <= slot) return { rotate: 0, interval: 0, depth: LABEL_LINE_PX, truncate: null }
  const cap = Math.min(LABEL_MAX_PX, Math.max(LABEL_MIN_PX, size.height / 4))
  const longest = Math.min(fullLength, cap)
  const truncate = fullLength > cap ? cap : null
  const rotate = slot * Math.SQRT1_2 >= LABEL_LINE_PX ? 45 : 90
  const interval = Math.max(0, Math.ceil(LABEL_LINE_PX / slot) - 1)
  const depth = rotate === 45 ? (longest + LABEL_LINE_PX) * Math.SQRT1_2 : longest
  return { rotate, interval, depth, truncate }
}

function categoryAxis(
  theme: ChartTheme,
  labels: string[],
  name: string,
  size: ChartSize,
  format?: (label: string) => string,
) {
  const { rotate, interval, depth, truncate } = labelLayout(format ? labels.map(format) : labels, size)
  return {
    type: 'category',
    data: labels,
    name,
    nameLocation: 'middle',
    nameGap: Math.round(depth + 16),
    nameTextStyle: axisText(theme),
    axisLine: { lineStyle: { color: theme.gridLine } },
    axisTick: { show: false },
    axisLabel: {
      ...axisText(theme),
      rotate,
      interval,
      ...(truncate ? { width: truncate, overflow: 'truncate' } : {}),
      hideOverlap: true,
      ...(format ? { formatter: format } : {}),
    },
    splitLine: { show: false },
  }
}

function valueAxis(
  theme: ChartTheme,
  name: string,
  format: (value: number) => string,
  size: ChartSize,
  side: 'left' | 'right' = 'left',
) {
  return {
    type: 'value',
    splitNumber: size.height < SHORT_CHART_PX ? 3 : 5,
    name,
    nameTextStyle: { ...axisText(theme), align: side },
    axisLabel: { ...axisText(theme), formatter: format },
    splitLine: { lineStyle: { color: theme.gridLine, type: 'dashed' } },
  }
}

const count = (value: number) => formatCell(value, 'count')
const compactCount = (value: number) =>
  new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(value)
const money = (value: number) => formatCell(value, 'money')
const compactMoney = (value: number) =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: 'USD',
    notation: 'compact',
    maximumFractionDigits: 1,
  }).format(value)
const percent = (value: number) => `${value}%`
const exactPercent = (value: number | null) => (value === null ? '–' : formatCell(value, 'percent'))

function barSeries(color: string, focus: 'self' | 'series' = 'self') {
  return {
    itemStyle: { color, borderRadius: [2, 2, 0, 0] },
    emphasis: { focus, itemStyle: { color, shadowBlur: 14, shadowColor: color } },
    blur: { itemStyle: { opacity: 0.2 } },
  }
}

function rankedItems(
  labels: string[],
  values: unknown[],
  display: (value: number) => string,
  color: string,
): LegendItem[] {
  const numbers = values.map(numberOf)
  const maximum = Math.max(1, ...numbers)
  return numbers
    .map((value, index) => ({
      key: `i:${index}`,
      label: labels[index],
      display: display(value),
      share: value / maximum,
      color,
      index,
      value,
    }))
    .sort((first, second) => second.value - first.value)
    .slice(0, LEGEND_ROWS)
    .map(({ value: _value, ...item }) => item)
}

function drilldownChart(data: ReportResponse, theme: ChartTheme, size: ChartSize): ChartSpec {
  const records = toRecords(data)
  const shown = records.slice(0, TOP_PLACES)
  const labels = shown.map((row) => String(row.label))
  return {
    legend: {
      title: 'Top by trips',
      mode: 'category',
      items: rankedItems(labels, shown.map((row) => row.trips), compactCount, theme.series[0]),
    },
    option: {
      ...base(theme),
      xAxis: categoryAxis(theme, labels, titleCase(data.level), size),
      yAxis: [valueAxis(theme, 'Number of trips', compactCount, size), { ...valueAxis(theme, 'Tip rate (%)', percent, size, 'right'), splitLine: { show: false } }],
      tooltip: tooltip(theme, { trigger: 'axis' }),
      series: [
        {
          name: 'Trips',
          type: 'bar',
          data: shown.map((row) => row.trips),
          ...barSeries(theme.series[0]),
          tooltip: { valueFormatter: (value: number) => count(value) },
        },
        {
          name: 'Tip rate',
          type: 'line',
          yAxisIndex: 1,
          data: shown.map((row) => row.tip_pct),
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { width: 2, type: 'dashed' },
          itemStyle: { color: theme.series[1] },
          tooltip: { valueFormatter: exactPercent },
        },
      ],
    },
    rowAt: (index) => shown[index] ?? null,
    note: records.length > TOP_PLACES ? `top ${TOP_PLACES} of ${records.length} by trips` : null,
  }
}

function pivotChart(data: ReportResponse, theme: ChartTheme): ChartSpec {
  const records = toRecords(data)
  const shown = records.slice(0, TOP_HEATMAP_PLACES)
  const hours = Array.from({ length: 24 }, (_, hour) => hour)
  const cells = shown.flatMap((row, rowIndex) =>
    hours.map((hour) => [hour, rowIndex, numberOf(row[`h${String(hour).padStart(2, '0')}`])]),
  )
  const maximum = Math.max(1, ...cells.map((cell) => cell[2]))
  const axisLabel = axisText(theme)
  return {
    legend: null,
    option: {
      ...base(theme),
      legend: { show: false },
      grid: { left: 8, right: 8, top: 24, bottom: 78, outerBoundsMode: 'same', outerBoundsContain: 'axisLabel' },
      xAxis: { type: 'category', data: hours.map(hourLabel), name: 'Pickup hour', nameLocation: 'middle', nameGap: 30, nameTextStyle: axisLabel, axisLabel, axisTick: { show: false }, axisLine: { show: false }, splitArea: { show: false } },
      yAxis: { type: 'category', data: shown.map((row) => String(row.label)), name: data.level === 'zone' ? 'Pickup zone' : 'Pickup borough', nameLocation: 'start', nameGap: 10, nameTextStyle: { ...axisLabel, align: 'left' }, inverse: true, axisLabel: { ...axisLabel, fontFamily: theme.fontBody, fontSize: 11, color: theme.text }, axisTick: { show: false }, axisLine: { show: false } },
      visualMap: {
        min: 0,
        max: maximum,
        orient: 'horizontal',
        left: 'center',
        bottom: 0,
        itemWidth: 10,
        itemHeight: 160,
        calculable: false,
        text: ['busier', 'quieter'],
        textStyle: { color: theme.subtle, fontFamily: theme.fontCode, fontSize: 10 },
        inRange: { color: theme.heat },
      },
      tooltip: tooltip(theme, {
        trigger: 'item',
        formatter: (params: { value: number[] }) =>
          `${shown[params.value[1]]?.label} · ${hourLabel(params.value[0])}<br/><b>${count(params.value[2])}</b> trips`,
      }),
      series: [
        {
          name: 'Trips',
          type: 'heatmap',
          data: cells,
          itemStyle: { borderColor: theme.surface, borderWidth: 2, borderRadius: 0 },
          emphasis: { itemStyle: { borderColor: theme.text, borderWidth: 1 } },
        },
      ],
    },
    rowAt: (index) => shown[index] ?? null,
    note: records.length > TOP_HEATMAP_PLACES ? `busiest ${TOP_HEATMAP_PLACES} of ${records.length}` : null,
  }
}

function rollupChart(data: ReportResponse, theme: ChartTheme, size: ChartSize): ChartSpec {
  const detail = toRecords(data).filter((row) => row.row_type === data.level)
  const labels = detail.map((row) => String(row.label))
  return {
    legend: {
      title: 'Top by revenue',
      mode: 'category',
      items: rankedItems(labels, detail.map((row) => row.revenue), compactMoney, theme.series[0]),
    },
    option: {
      ...base(theme),
      xAxis: categoryAxis(theme, labels, titleCase(data.level), size, periodLabel(labels)),
      yAxis: [valueAxis(theme, 'Revenue (USD)', compactMoney, size), { ...valueAxis(theme, 'Number of trips', compactCount, size, 'right'), splitLine: { show: false } }],
      tooltip: tooltip(theme, { trigger: 'axis' }),
      series: [
        {
          name: 'Revenue',
          type: 'bar',
          data: detail.map((row) => row.revenue),
          ...barSeries(theme.series[0]),
          tooltip: { valueFormatter: (value: number) => money(value) },
        },
        {
          name: 'Trips',
          type: 'line',
          yAxisIndex: 1,
          data: detail.map((row) => row.trips),
          smooth: true,
          symbol: detail.length > 40 ? 'none' : 'circle',
          symbolSize: 6,
          itemStyle: { color: theme.series[1] },
          tooltip: { valueFormatter: (value: number) => count(value) },
        },
      ],
    },
    rowAt: (index) => detail[index] ?? null,
    note: 'subtotal rows are in the table; the chart shows the detail rows',
  }
}

function cardtipChart(data: ReportResponse, theme: ChartTheme, size: ChartSize): ChartSpec {
  const detail = toRecords(data).filter((row) => row.row_type === 'borough_daytype')
  const boroughs = [...new Set(detail.map((row) => String(row.borough)))]
  const valueFor = (borough: string, dayType: string) =>
    detail.find((row) => row.borough === borough && row.day_type === dayType)?.tip_pct ?? null
  // Two bars share each borough's slot; a value that is wider than its bar is
  // turned upright so neighbouring values do not run into each other.
  const barWidth = categorySlot(boroughs.length, size.width) / 2.4
  const upright = barWidth < '00.00%'.length * LABEL_CHARACTER_PX
  // Every placement field is set in both layouts: ECharts keeps a label's old
  // rotation when a later option leaves `rotate` out, so going from a narrow to
  // a wide chart would otherwise leave upright labels centred on the bar edge.
  const label = {
    show: true,
    position: 'top',
    distance: 4,
    ...(upright
      ? { rotate: 90, align: 'left', verticalAlign: 'middle' }
      : { rotate: 0, align: 'center', verticalAlign: 'bottom' }),
    color: theme.subtle,
    fontFamily: theme.fontCode,
    fontSize: 10,
    formatter: (params: { value: number | null }) => (params.value === null ? '' : exactPercent(params.value)),
  }
  return {
    legend: null,
    option: {
      ...base(theme),
      xAxis: categoryAxis(theme, boroughs, 'Borough', size),
      yAxis: valueAxis(theme, 'Tip rate (%)', percent, size),
      tooltip: tooltip(theme, {
        trigger: 'axis',
        valueFormatter: (value: number | null) => (value === null ? 'no trips' : exactPercent(value)),
      }),
      series: ['Weekday', 'Weekend'].map((dayType, index) => ({
        name: dayType,
        type: 'bar',
        data: boroughs.map((borough) => valueFor(borough, dayType)),
        ...barSeries(theme.series[index]),
        label,
        barGap: '15%',
      })),
    },
    rowAt: () => null,
    note: null,
  }
}

function rateShareChart(data: ReportResponse, theme: ChartTheme, size: ChartSize): ChartSpec {
  const records = toRecords(data)
  const boroughs = [...new Set(records.map((row) => String(row.borough)))]
  const byPeriod = boroughs.length === 1
  const categories = byPeriod ? [...new Set(records.map((row) => String(row.period)))] : boroughs
  const categoryOf = (row: RowRecord) => String(byPeriod ? row.period : row.borough)
  const rateCodes = [...new Set(records.map((row) => String(row.rate_code)))]

  // Shares are recomputed from trips, so they stay correct when a borough's
  // months are combined into one bar.
  const trips = new Map<string, number>()
  const totals = new Map<string, number>()
  for (const row of records) {
    const key = `${categoryOf(row)}|${row.rate_code}`
    trips.set(key, (trips.get(key) ?? 0) + numberOf(row.trips))
    totals.set(categoryOf(row), (totals.get(categoryOf(row)) ?? 0) + numberOf(row.trips))
  }
  const share = (category: string, rateCode: string) => {
    const total = totals.get(category) ?? 0
    return total === 0 ? 0 : Math.round((10000 * (trips.get(`${category}|${rateCode}`) ?? 0)) / total) / 100
  }
  const firstRowOf = (category: string) => records.find((row) => categoryOf(row) === category) ?? null

  const overall = rateCodes.map((rateCode) =>
    records.filter((row) => row.rate_code === rateCode).reduce((sum, row) => sum + numberOf(row.trips), 0),
  )
  const overallTotal = Math.max(1, overall.reduce((sum, value) => sum + value, 0))
  const overallMaximum = Math.max(1, ...overall)

  return {
    legend: {
      title: 'Fare rates',
      mode: 'series',
      items: rateCodes
        .map((rateCode, index) => ({
          key: `s:${rateCode}`,
          label: rateCode,
          display: exactPercent(Math.round((10000 * overall[index]) / overallTotal) / 100),
          share: overall[index] / overallMaximum,
          color: theme.series[index % theme.series.length],
          series: rateCode,
        }))
        .slice(0, 12),
    },
    option: {
      ...base(theme),
      grid: { left: 8, right: 8, top: 40, bottom: 8, outerBoundsMode: 'same', outerBoundsContain: 'all' },
      legend: { show: false },
      xAxis: categoryAxis(theme, categories, byPeriod ? 'Period' : 'Borough', size, byPeriod ? periodLabel(categories) : undefined),
      yAxis: { ...valueAxis(theme, 'Share of trips (%)', percent, size), max: 100 },
      tooltip: tooltip(theme, { trigger: 'axis', valueFormatter: exactPercent }),
      series: rateCodes.map((rateCode, index) => ({
        name: rateCode,
        type: 'bar',
        stack: 'share',
        data: categories.map((category) => share(category, rateCode)),
        ...barSeries(theme.series[index % theme.series.length], 'series'),
      })),
    },
    rowAt: (index) => (data.level === 'year' && !byPeriod ? firstRowOf(categories[index]) : null),
    note: byPeriod ? null : data.level === 'month' ? 'each bar adds up all months in the range' : null,
  }
}

const BUILDERS: Record<string, (data: ReportResponse, theme: ChartTheme, size: ChartSize) => ChartSpec> = {
  drilldown: drilldownChart,
  pivot: pivotChart,
  rollup: rollupChart,
  cardtip: cardtipChart,
  rate_share: rateShareChart,
}

export function chartFor(
  data: ReportResponse,
  theme: ChartTheme,
  size: ChartSize = DEFAULT_CHART_SIZE,
): ChartSpec | null {
  const build = BUILDERS[data.report]
  return build ? build(data, theme, size) : null
}
