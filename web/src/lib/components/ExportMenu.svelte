<script lang="ts">
  import { useQueryClient } from '@tanstack/svelte-query'
  import DownloadIcon from '@lucide/svelte/icons/download'
  import FileImageIcon from '@lucide/svelte/icons/file-image'
  import FileSpreadsheetIcon from '@lucide/svelte/icons/file-spreadsheet'
  import FileTextIcon from '@lucide/svelte/icons/file-text'
  import ShapesIcon from '@lucide/svelte/icons/shapes'
  import { toast } from 'svelte-sonner'
  import * as DropdownMenu from '$lib/components/ui/dropdown-menu'
  import { buttonVariants } from '$lib/components/ui/button'
  import type { FilterOption, ReportResponse, ZoneOption } from '$lib/api/schemas'
  import { FILTER_LABELS, isNumericFormat, columnSpec, type ReportPresentation } from '$lib/reports/catalog'
  import type { Filters } from '$lib/state/view.svelte'
  import { toCsv } from '$lib/export/csv'
  import { downloadBlob, exportFileName } from '$lib/export/download'
  import { svgToPng, svgWithBackground } from '$lib/export/image'
  import { exportTable } from '$lib/export/table-rows'
  import { renderChartSvg } from '$lib/charts/render'

  type ChartHandle = {
    svgMarkup: () => string | null
    size: () => { width: number; height: number }
  }

  let {
    data,
    presentation,
    operation,
    levelName,
    filters,
    chart,
    anchor,
  }: {
    data: ReportResponse
    presentation: ReportPresentation
    operation: string
    levelName: string
    filters: Filters
    chart: ChartHandle | undefined
    anchor?: HTMLElement | null
  } = $props()

  const queryClient = useQueryClient()
  let busy = $state(false)

  const LIST_KEYS: Record<string, string[]> = {
    borough: ['filters', 'borough'],
    payment_type: ['filters', 'payment_type'],
    vendor: ['filters', 'vendor'],
    rate_code: ['filters', 'rate_code'],
  }

  // Filter values as people see them ("Credit card", not 1).
  function filterLine(): string {
    const parts = Object.entries(filters).map(([name, value]) => {
      let shown = value
      if (name === 'zone') {
        const zones = queryClient.getQueryData<ZoneOption[]>(['filters', 'zones', null])
        shown = zones?.find((zone) => String(zone.id) === value)?.label ?? value
      } else if (LIST_KEYS[name]) {
        const options = queryClient.getQueryData<FilterOption[]>(LIST_KEYS[name])
        shown = options?.find((option) => String(option.id) === value)?.label ?? value
      }
      return `${FILTER_LABELS[name] ?? name}: ${shown}`
    })
    return parts.length > 0 ? `Filters · ${parts.join(' · ')}` : 'Filters · none'
  }

  function background(): string {
    return getComputedStyle(document.documentElement).getPropertyValue('--surface').trim()
  }

  async function chartPng(): Promise<{ png: Blob; width: number; height: number } | null> {
    const svg = chart?.svgMarkup()
    if (!svg || !chart) return null
    const { width, height } = chart.size()
    return { png: await svgToPng(svg, width, height, background()), width, height }
  }

  async function printChartPng(): Promise<{ png: Blob; width: number; height: number } | null> {
    if (!chart) return null
    const { width, height } = chart.size()
    const rendered = renderChartSvg(data, 'rose-pine-dawn', width, height)
    if (!rendered) return null
    return { png: await svgToPng(rendered.svg, width, height, rendered.background), width, height }
  }

  async function run(label: string, action: () => Promise<void>) {
    busy = true
    try {
      await action()
      toast.success(`${label} downloaded`)
    } catch (error) {
      toast.error(`${label} failed`, { description: error instanceof Error ? error.message : undefined })
    } finally {
      busy = false
    }
  }

  const exportChartPng = () =>
    run('Chart image', async () => {
      const image = await chartPng()
      if (!image) throw new Error('There is no chart to export.')
      downloadBlob(image.png, exportFileName(data.report, data.level, 'png'))
    })

  const exportChartSvg = () =>
    run('Chart SVG', async () => {
      const svg = chart?.svgMarkup()
      if (!svg) throw new Error('There is no chart to export.')
      const blob = new Blob([svgWithBackground(svg, background())], { type: 'image/svg+xml' })
      downloadBlob(blob, exportFileName(data.report, data.level, 'svg'))
    })

  const exportCsv = () =>
    run('Table CSV', async () => {
      const table = exportTable(data, presentation, 'raw')
      downloadBlob(toCsv(table.headers, table.rows), exportFileName(data.report, data.level, 'csv'))
    })

  const exportPdf = () =>
    run('PDF report', async () => {
      const { buildPdf } = await import('$lib/export/pdf')
      const table = exportTable(data, presentation, 'display')
      const hasRowType = data.columns.includes('row_type')
      const visible = data.columns.filter((name) => !columnSpec(presentation, name).hidden)
      const offset = hasRowType ? 1 : 0
      const blob = await buildPdf({
        title: presentation.title,
        question: presentation.question,
        operation,
        details: [
          `Level · ${levelName} · ${data.rows.length.toLocaleString()} rows`,
          filterLine(),
          `Generated · ${new Date().toLocaleString()}`,
        ],
        chart: await printChartPng(),
        headers: table.headers,
        rows: table.rows,
        numericColumns: visible
          .map((name, index) => (isNumericFormat(columnSpec(presentation, name).format) ? index + offset : -1))
          .filter((index) => index >= 0),
        subtotalRows: table.rows
          .map((row, index) => (hasRowType && row[0] !== 'Detail' ? index : -1))
          .filter((index) => index >= 0),
      })
      downloadBlob(blob, exportFileName(data.report, data.level, 'pdf'))
    })
</script>

<DropdownMenu.Root>
  <DropdownMenu.Trigger
    class={buttonVariants({ variant: 'outline', size: 'sm' })}
    disabled={busy}
    aria-busy={busy}
  >
    <DownloadIcon />
    {busy ? 'Exporting' : 'Export'}
  </DropdownMenu.Trigger>
  <DropdownMenu.Content align="end" customAnchor={anchor ?? null} class="w-56 rounded-2xl">
    <DropdownMenu.Label class="eyebrow">Chart</DropdownMenu.Label>
    <DropdownMenu.Item onSelect={exportChartPng} disabled={!chart}>
      <FileImageIcon /> Image (PNG)
    </DropdownMenu.Item>
    <DropdownMenu.Item onSelect={exportChartSvg} disabled={!chart}>
      <ShapesIcon /> Vector (SVG)
    </DropdownMenu.Item>
    <DropdownMenu.Separator />
    <DropdownMenu.Label class="eyebrow">Data</DropdownMenu.Label>
    <DropdownMenu.Item onSelect={exportCsv}>
      <FileSpreadsheetIcon /> Table (CSV)
    </DropdownMenu.Item>
    <DropdownMenu.Item onSelect={exportPdf}>
      <FileTextIcon /> Report with chart (PDF)
    </DropdownMenu.Item>
  </DropdownMenu.Content>
</DropdownMenu.Root>
