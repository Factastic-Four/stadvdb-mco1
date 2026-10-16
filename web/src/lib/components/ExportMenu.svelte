<script lang="ts">
  import { useQueryClient } from '@tanstack/svelte-query'
  import DownloadIcon from '@lucide/svelte/icons/download'
  import FileImageIcon from '@lucide/svelte/icons/file-image'
  import FileSpreadsheetIcon from '@lucide/svelte/icons/file-spreadsheet'
  import ShapesIcon from '@lucide/svelte/icons/shapes'
  import { toast } from 'svelte-sonner'
  import * as DropdownMenu from '$lib/components/ui/dropdown-menu'
  import { buttonVariants } from '$lib/components/ui/button'
  import type { FilterOption, ReportResponse, ZoneOption } from '$lib/api/schemas'
  import { FILTER_LABELS, type ReportPresentation } from '$lib/reports/catalog'
  import type { Filters } from '$lib/state/view.svelte'
  import { toCsv } from '$lib/export/csv'
  import { downloadBlob, exportFileName } from '$lib/export/download'
  import { svgToPng, svgWithBackground } from '$lib/export/image'
  import { exportTable } from '$lib/export/table-rows'

  type ChartHandle = {
    svgMarkup: () => string | null
    size: () => { width: number; height: number }
  }

  let {
    data,
    presentation,
    filters,
    chart,
    anchor,
  }: {
    data: ReportResponse
    presentation: ReportPresentation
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
    taxi_type: ['filters', 'taxi_type'],
  }

  function shownValue(name: string, value: string): string {
    if (name === 'zone') {
      const zones = queryClient.getQueryData<ZoneOption[]>(['filters', 'zones', null])
      return zones?.find((zone) => String(zone.id) === value)?.label ?? value
    }
    if (!LIST_KEYS[name]) return value
    const options = queryClient.getQueryData<FilterOption[]>(LIST_KEYS[name])
    return options?.find((option) => String(option.id) === value)?.label ?? value
  }

  function filterSummary(): string {
    const parts = Object.entries(filters).map(
      ([name, value]) => `${FILTER_LABELS[name] ?? name}: ${shownValue(name, value)}`,
    )
    const taxi = filters.taxi_type ? [] : [`${FILTER_LABELS.taxi_type}: All`]
    const all = [...taxi, ...parts]
    return `Filters · ${all.join(' · ')}`
  }

  const fileTag = () => (filters.taxi_type ? shownValue('taxi_type', filters.taxi_type) : 'all')
  const fileName = (extension: string) =>
    exportFileName(data.report, data.level, extension, fileTag())

  function background(): string {
    return getComputedStyle(document.documentElement).getPropertyValue('--surface').trim()
  }

  async function chartPng(): Promise<{ png: Blob; width: number; height: number } | null> {
    const svg = chart?.svgMarkup()
    if (!svg || !chart) return null
    const { width, height } = chart.size()
    return { png: await svgToPng(svg, width, height, background()), width, height }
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
      downloadBlob(image.png, fileName('png'))
    })

  const exportChartSvg = () =>
    run('Chart SVG', async () => {
      const svg = chart?.svgMarkup()
      if (!svg) throw new Error('There is no chart to export.')
      const blob = new Blob([svgWithBackground(svg, background())], { type: 'image/svg+xml' })
      downloadBlob(blob, fileName('svg'))
    })

  const exportCsv = () =>
    run('Table CSV', async () => {
      const table = exportTable(data, presentation, 'raw')
      downloadBlob(toCsv(table.headers, table.rows, filterSummary()), fileName('csv'))
    })
</script>

<DropdownMenu.Root>
  <DropdownMenu.Trigger
    class={buttonVariants({ variant: 'ghost', size: 'sm' }) + ' text-muted-foreground'}
    aria-label="Export"
    disabled={busy}
    aria-busy={busy}
  >
    <DownloadIcon />
    <span class="hidden sm:inline">{busy ? 'Exporting' : 'Export'}</span>
  </DropdownMenu.Trigger>
  <DropdownMenu.Content align="end" customAnchor={anchor ?? null} class="w-56 rounded-lg">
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
  </DropdownMenu.Content>
</DropdownMenu.Root>
