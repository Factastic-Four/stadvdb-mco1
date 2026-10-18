<script lang="ts">
  import { createQuery } from '@tanstack/svelte-query'
  import { onMount } from 'svelte'
  import MaximizeIcon from '@lucide/svelte/icons/maximize'
  import MinusIcon from '@lucide/svelte/icons/minus'
  import PauseIcon from '@lucide/svelte/icons/pause'
  import PlayIcon from '@lucide/svelte/icons/play'
  import PlusIcon from '@lucide/svelte/icons/plus'
  import ScanSearchIcon from '@lucide/svelte/icons/scan-search'
  import type { ReportResponse } from '$lib/api/schemas'
  import { echarts } from '$lib/charts/echarts'
  import { readChartTheme } from '$lib/charts/theme'
  import {
    MAP_METRICS,
    boroughFocus,
    buildMapOption,
    focusFor,
    loadZoneMap,
    type MapLevel,
    type MapMetric,
    type MapSide,
    type ZoneStat,
  } from '$lib/charts/zone-map'
  import { columnSpec, formatCell, type ReportPresentation } from '$lib/reports/catalog'
  import { theme } from '$lib/state/theme.svelte'
  import { Button } from '$lib/components/ui/button'
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import * as Tooltip from '$lib/components/ui/tooltip'
  import ErrorState from './ErrorState.svelte'
  import LoadingState from './LoadingState.svelte'

  const ZOOM_STEP = 1.5
  const PLAY_INTERVAL_MILLISECONDS = 800
  const HOUR_COLUMN = /^h(\d{2})$/

  let {
    data,
    presentation,
    level,
    selected,
    focusBorough,
    onZone,
    hoveredId = $bindable(null),
    side = $bindable(null),
  }: {
    data: ReportResponse
    presentation: ReportPresentation
    level: MapLevel
    selected: string | undefined
    focusBorough?: string
    onZone: (zone: string | null) => void
    hoveredId?: string | null
    side?: MapSide | null
  } = $props()

  const zoneMap = createQuery(() => ({
    queryKey: ['zone-map', level],
    queryFn: () => loadZoneMap(level),
    staleTime: Number.POSITIVE_INFINITY,
    retry: 1,
  }))

  const baseMetrics = $derived(MAP_METRICS[data.report] ?? [])
  const hourly = $derived(data.columns.some((name) => HOUR_COLUMN.test(name)))
  let metricKey = $state<string | null>(null)
  let hour = $state<number | null>(null)
  let playing = $state(false)

  const hourPad = (value: number) => String(value).padStart(2, '0')

  const metric = $derived.by((): MapMetric | undefined => {
    if (hourly && hour !== null) {
      return { key: `h${hourPad(hour)}`, label: `Trips at ${hourPad(hour)}:00`, format: 'count' }
    }
    return baseMetrics.find((candidate) => candidate.key === metricKey) ?? baseMetrics[0]
  })

  const hourScaleMax = $derived.by(() => {
    if (!hourly || hour === null) return undefined
    let maximum = 1
    data.columns.forEach((name, column) => {
      if (!HOUR_COLUMN.test(name)) return
      for (const row of data.rows) {
        const value = row[column]
        if (typeof value === 'number') maximum = Math.max(maximum, value)
      }
    })
    return maximum
  })

  let element = $state<HTMLDivElement | null>(null)
  let chart = $state.raw<ReturnType<typeof echarts.init> | null>(null)
  let lit: string | null = null

  const focus = $derived(zoneMap.data && focusBorough ? boroughFocus(zoneMap.data, focusBorough) : undefined)

  const built = $derived.by(() => {
    void theme.current
    if (!zoneMap.data || !metric) return null
    return buildMapOption({
      level,
      data,
      metric,
      zoneMap: zoneMap.data,
      selected,
      theme: readChartTheme(),
      scaleMax: hourScaleMax,
      focus,
    })
  })

  onMount(() => {
    if (!element) return
    const instance = echarts.init(element, null, { renderer: 'svg' })
    chart = instance
    instance.on('click', (params: { name?: string }) => {
      if (!params.name) return
      onZone(params.name === selected ? null : params.name)
    })
    instance.on('mouseover', (params: { name?: string }) => {
      hoveredId = params.name ?? null
    })
    instance.on('mouseout', () => {
      hoveredId = null
    })
    const resize = new ResizeObserver(() => instance.resize())
    resize.observe(element)
    return () => {
      resize.disconnect()
      instance.dispose()
      chart = null
      side = null
      hoveredId = null
    }
  })

  $effect(() => {
    if (!chart || !built) return
    chart.setOption(built.option)
  })

  $effect(() => {
    const instance = chart
    const next = hoveredId
    if (!instance) return
    if (lit) instance.dispatchAction({ type: 'downplay', seriesIndex: 0, name: lit })
    if (next) instance.dispatchAction({ type: 'highlight', seriesIndex: 0, name: next })
    lit = next
  })

  $effect(() => {
    void data.report
    hour = null
    playing = false
    metricKey = null
  })

  $effect(() => {
    if (!playing) return
    const timer = setInterval(() => {
      hour = ((hour ?? -1) + 1) % 24
    }, PLAY_INTERVAL_MILLISECONDS)
    return () => clearInterval(timer)
  })

  function zoomBy(factor: number) {
    if (!chart || !element) return
    chart.dispatchAction({
      type: 'geoRoam',
      seriesIndex: 0,
      zoom: factor,
      originX: element.clientWidth / 2,
      originY: element.clientHeight / 2,
    })
  }

  function resetView() {
    if (chart && built) chart.setOption(built.option, true)
  }

  function zoomToSelected() {
    const shape = selected ? zoneMap.data?.zones.get(selected) : undefined
    if (!chart || !shape) return
    chart.setOption({ series: [focusFor(shape.bbox)] })
  }

  function togglePlay() {
    if (playing) {
      playing = false
      return
    }
    if (hour === null) hour = 0
    playing = true
  }

  const selectedShape = $derived(selected ? zoneMap.data?.zones.get(selected) : undefined)

  const stats = $derived.by((): ZoneStat[] => {
    if (!selectedShape) return []
    const keyColumn = data.columns.indexOf(level === 'zone' ? 'location_key' : 'label')
    const row = data.rows.find((cells) => String(cells[keyColumn]) === selected)
    if (!row) return []
    const record = Object.fromEntries(data.columns.map((name, index) => [name, row[index]]))
    if (hourly) {
      const hours = data.columns
        .filter((name) => HOUR_COLUMN.test(name))
        .map((name) => ({ name, value: typeof record[name] === 'number' ? (record[name] as number) : 0 }))
      const busiest = hours.reduce((best, next) => (next.value > best.value ? next : best), hours[0])
      return [
        { label: 'Trips', value: formatCell(record.total ?? null, 'count') },
        { label: 'Busiest hour', value: `${busiest.name.slice(1)}:00` },
      ]
    }
    return data.columns
      .filter((name) => name !== 'label' && !columnSpec(presentation, name).hidden)
      .map((name) => {
        const spec = columnSpec(presentation, name)
        return { label: spec.label, value: formatCell(record[name] ?? null, spec.format) }
      })
  })

  $effect(() => {
    side = built
      ? {
          title: `Top ${level === 'zone' ? 'zones' : 'boroughs'} · ${metric?.label.toLowerCase()}`,
          ranking: built.ranking,
          detail: selectedShape
            ? { zone: selectedShape.zone, borough: selectedShape.borough, stats }
            : null,
        }
      : null
  })

  const hiddenNote = $derived.by(() => {
    const summary = built?.summary
    if (!summary) return null
    const parts: string[] = []
    if (summary.hiddenRows > 0) {
      const value = metric?.format === 'count' ? ` (${formatCell(summary.hiddenValue, 'count')} trips)` : ''
      const one = summary.hiddenRows === 1
      const noun = level === 'zone' ? 'zone' : 'borough'
      parts.push(`${summary.hiddenRows} ${noun}${one ? '' : 's'} without a shape${value} ${one ? 'is' : 'are'} only in the table`)
    }
    return parts.length > 0 ? parts.join(' · ') : null
  })

  export function svgMarkup(): string | null {
    return chart ? chart.renderToSVGString() : null
  }

  export function size(): { width: number; height: number } {
    return { width: element?.clientWidth ?? 800, height: element?.clientHeight ?? 400 }
  }
</script>

{#snippet control(label: string, onclick: () => void, disabled: boolean, icon: typeof PlusIcon)}
  {@const Icon = icon}
  <Tooltip.Root>
    <Tooltip.Trigger>
      {#snippet child({ props })}
        <Button
          {...props}
          variant="outline"
          size="icon-sm"
          class="bg-background/80 backdrop-blur"
          aria-label={label}
          {disabled}
          {onclick}
        >
          <Icon />
        </Button>
      {/snippet}
    </Tooltip.Trigger>
    <Tooltip.Content side="left">{label}</Tooltip.Content>
  </Tooltip.Root>
{/snippet}

<figure class="relative flex h-full min-h-0 w-full flex-col gap-2">
  {#if baseMetrics.length > 1 && metric}
    <div class="absolute top-0 left-0 z-10">
      <ToggleGroup.Root
        type="single"
        bind:value={() => metric.key, (value) => value && (metricKey = value)}
        variant="outline"
        size="sm"
        aria-label="Map metric"
      >
        {#each baseMetrics as option (option.key)}
          <ToggleGroup.Item value={option.key} class="bg-background/80 font-mono text-xs backdrop-blur">
            {option.label}
          </ToggleGroup.Item>
        {/each}
      </ToggleGroup.Root>
    </div>
  {/if}

  {#if zoneMap.isError}
    <ErrorState error={zoneMap.error} onRetry={() => zoneMap.refetch()} />
  {:else if zoneMap.isPending}
    <LoadingState rows={4} />
  {/if}

  <div class="relative min-h-0 w-full flex-1" class:hidden={!zoneMap.data}>
    <div
      bind:this={element}
      class="h-full w-full"
      role="img"
      aria-label="Map of pickup {level === 'zone' ? 'zones' : 'boroughs'} colored by {metric?.label.toLowerCase()}"
    ></div>
    <div class="absolute top-0 right-0 flex flex-col gap-1">
      {@render control('Zoom in', () => zoomBy(ZOOM_STEP), false, PlusIcon)}
      {@render control('Zoom out', () => zoomBy(1 / ZOOM_STEP), false, MinusIcon)}
      {@render control('Reset view', resetView, false, MaximizeIcon)}
      {@render control('Zoom to selected zone', zoomToSelected, !selectedShape, ScanSearchIcon)}
    </div>
  </div>

  {#if hourly && zoneMap.data}
    <div class="flex shrink-0 flex-wrap items-center gap-3 border-t border-border/50 pt-2">
      <Button variant="outline" size="icon-sm" aria-label={playing ? 'Pause' : 'Play through the day'} onclick={togglePlay}>
        {#if playing}<PauseIcon />{:else}<PlayIcon />{/if}
      </Button>
      <input
        type="range"
        min="0"
        max="23"
        step="1"
        aria-label="Hour of day"
        value={hour ?? 0}
        disabled={hour === null}
        oninput={(event) => {
          playing = false
          hour = Number(event.currentTarget.value)
        }}
        class="hour-slider h-1 min-w-32 flex-1"
      />
      <span class="numeric w-20 text-sm whitespace-nowrap text-text">{hour === null ? 'all hours' : `${hourPad(hour)}:00`}</span>
      <Button
        variant="ghost"
        size="sm"
        class="text-muted-foreground"
        disabled={hour === null}
        onclick={() => {
          playing = false
          hour = null
        }}
      >
        All hours
      </Button>
    </div>
  {/if}

  {#if hiddenNote}
    <figcaption class="voice shrink-0 text-faint">{hiddenNote}</figcaption>
  {/if}
</figure>

<style>
  .hour-slider {
    accent-color: var(--iris);
  }
  .hour-slider:disabled {
    opacity: 0.4;
  }
</style>
