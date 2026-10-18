<script lang="ts">
  import { onMount } from 'svelte'
  import type { ReportResponse } from '$lib/api/schemas'
  import { echarts } from '$lib/charts/echarts'
  import { chartFor, type ChartLegendSpec, type ChartSize } from '$lib/charts/options'
  import { readChartTheme } from '$lib/charts/theme'
  import type { RowRecord } from '$lib/reports/drill'
  import { theme } from '$lib/state/theme.svelte'

  let {
    data,
    canDrill,
    onRow,
    hoveredKey = $bindable(null),
    legend = $bindable(null),
  }: {
    data: ReportResponse
    canDrill: (row: RowRecord) => boolean
    onRow: (row: RowRecord) => void
    hoveredKey?: string | null
    legend?: ChartLegendSpec | null
  } = $props()

  let element: HTMLDivElement
  let lit: Record<string, unknown> | null = null

  let chart = $state.raw<ReturnType<typeof echarts.init> | null>(null)
  // Rounded so a resize only rebuilds the chart when the label layout could change.
  let chartSize = $state<ChartSize>()

  const spec = $derived.by(() => {
    void theme.current
    return chartFor(data, readChartTheme(), chartSize)
  })

  onMount(() => {
    chart = echarts.init(element, null, { renderer: 'svg' })
    chart.on('click', (params: { dataIndex?: number; value?: unknown; seriesType?: string }) => {
      if (!spec) return
      const categoryIndex =
        params.seriesType === 'heatmap' && Array.isArray(params.value)
          ? Number(params.value[1])
          : (params.dataIndex ?? -1)
      const row = spec.rowAt(categoryIndex)
      if (row && canDrill(row)) onRow(row)
    })
    chart.on('mouseover', (params: { dataIndex?: number; seriesName?: string; seriesType?: string }) => {
      if (!spec?.legend || params.seriesType === 'heatmap') return
      hoveredKey =
        spec.legend.mode === 'series' ? `s:${params.seriesName}` : `i:${params.dataIndex ?? -1}`
    })
    chart.on('mouseout', () => {
      hoveredKey = null
    })
    const resize = new ResizeObserver(() => {
      chart?.resize()
      const width = Math.round(element.clientWidth / 16) * 16
      const height = Math.round(element.clientHeight / 16) * 16
      if (chartSize?.width !== width || chartSize?.height !== height) chartSize = { width, height }
    })
    resize.observe(element)
    return () => {
      resize.disconnect()
      chart?.dispose()
      chart = null
      legend = null
      hoveredKey = null
    }
  })

  $effect(() => {
    if (!chart || !spec) return
    chart.setOption(spec.option, true)
  })

  $effect(() => {
    legend = spec?.legend ?? null
  })

  function actionFor(key: string): Record<string, unknown> | null {
    const item = spec?.legend?.items.find((candidate) => candidate.key === key)
    if (!item) return null
    return item.series !== undefined ? { seriesName: item.series } : { dataIndex: item.index }
  }

  $effect(() => {
    const instance = chart
    const next = hoveredKey === null ? null : actionFor(hoveredKey)
    if (!instance) return
    if (lit) instance.dispatchAction({ type: 'downplay', ...lit })
    if (next) instance.dispatchAction({ type: 'highlight', ...next })
    lit = next
  })

  export function rowAt(index: number): RowRecord | null {
    return spec?.rowAt(index) ?? null
  }

  export function svgMarkup(): string | null {
    return chart ? chart.renderToSVGString() : null
  }

  export function size(): { width: number; height: number } {
    return { width: element?.clientWidth ?? 800, height: element?.clientHeight ?? 320 }
  }
</script>

<figure class="flex h-full min-h-0 w-full flex-col gap-2">
  <div bind:this={element} class="min-h-0 w-full flex-1" role="img" aria-label="Chart of the results"></div>
  {#if spec?.note}
    <figcaption class="voice shrink-0 text-faint">{spec.note}</figcaption>
  {/if}
</figure>
