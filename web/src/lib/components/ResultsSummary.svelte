<script lang="ts">
  import type { Component } from 'svelte'
  import CarTaxiFrontIcon from '@lucide/svelte/icons/car-taxi-front'
  import CircleDollarSignIcon from '@lucide/svelte/icons/circle-dollar-sign'
  import Rows3Icon from '@lucide/svelte/icons/rows-3'
  import type { ReportResponse } from '$lib/api/schemas'
  import { formatCell, formatCompactMoney } from '$lib/reports/catalog'
  import MetricCard from './MetricCard.svelte'

  let { data, levelName }: { data: ReportResponse; levelName: string } = $props()

  type Metric = {
    label: string
    value: number
    format: (value: number) => string
    icon: Component
    tone: string
    note?: string
  }

  const trips = $derived(data.totals.trips ?? data.totals.total ?? null)
  const revenue = $derived(data.totals.revenue ?? null)

  const metrics = $derived<Metric[]>(
    [
      typeof trips === 'number'
        ? {
            label: 'Trips',
            value: trips,
            format: (value: number) => formatCell(Math.round(value), 'count'),
            icon: CarTaxiFrontIcon as unknown as Component,
            tone: 'var(--iris)',
          }
        : null,
      typeof revenue === 'number'
        ? {
            label: 'Revenue',
            value: revenue,
            format: formatCompactMoney,
            icon: CircleDollarSignIcon as unknown as Component,
            tone: 'var(--foam)',
          }
        : null,
      {
        label: data.rows.length === 1 ? 'Row' : 'Rows',
        value: data.rows.length,
        format: (value: number) => formatCell(Math.round(value), 'count'),
        icon: Rows3Icon as unknown as Component,
        tone: 'var(--rose)',
        note: `by ${levelName.toLowerCase()}`,
      },
    ].filter((metric) => metric !== null),
  )
</script>

<div class="flex flex-wrap gap-3 xl:flex-col xl:flex-nowrap xl:gap-4">
  {#each metrics as metric, index (metric.label)}
    <MetricCard {...metric} {index} />
  {/each}
</div>
