<script lang="ts">
  import { onMount } from 'svelte'
  import type { ReportResponse } from '$lib/api/schemas'
  import { echarts } from '$lib/charts/echarts'
  import { chartFor } from '$lib/charts/options'
  import { readChartTheme } from '$lib/charts/theme'
  import type { RowRecord } from '$lib/reports/drill'
  import { theme } from '$lib/state/theme.svelte'

  let {
    data,
    canDrill,
    onRow,
  }: {
    data: ReportResponse
    canDrill: (row: RowRecord) => boolean
    onRow: (row: RowRecord) => void
  } = $props()

  let element: HTMLDivElement
  let chart = $state.raw<ReturnType<typeof echarts.init> | null>(null)

  const spec = $derived.by(() => {
    void theme.current
    return chartFor(data, readChartTheme())
  })
  const height = $derived(data.report === 'pivot' ? 440 : 320)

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
    const resize = new ResizeObserver(() => chart?.resize())
    resize.observe(element)
    return () => {
      resize.disconnect()
      chart?.dispose()
      chart = null
    }
  })

  $effect(() => {
    if (!chart || !spec) return
    chart.setOption(spec.option, true)
  })

  $effect(() => {
    void height
    chart?.resize()
  })

  export function svgMarkup(): string | null {
    return chart ? chart.renderToSVGString() : null
  }

  export function size(): { width: number; height: number } {
    return { width: element?.clientWidth ?? 800, height }
  }
</script>

<figure class="flex flex-col gap-2">
  <div bind:this={element} class="w-full" style:height={`${height}px`} role="img" aria-label="Chart of the results"></div>
  {#if spec?.note}
    <figcaption class="voice text-faint">{spec.note}</figcaption>
  {/if}
</figure>
