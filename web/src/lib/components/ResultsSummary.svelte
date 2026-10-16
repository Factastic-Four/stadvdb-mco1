<script lang="ts">
  import type { ReportResponse } from '$lib/api/schemas'
  import { formatCell, formatCompactMoney } from '$lib/reports/catalog'

  let { data, levelName }: { data: ReportResponse; levelName: string } = $props()

  const trips = $derived(data.totals.trips ?? data.totals.total ?? null)
  const revenue = $derived(data.totals.revenue ?? null)

  const parts = $derived(
    [
      typeof trips === 'number' ? `${formatCell(trips, 'count')} trips` : null,
      typeof revenue === 'number' ? `${formatCompactMoney(revenue)} revenue` : null,
      `${formatCell(data.rows.length, 'count')} ${data.rows.length === 1 ? 'row' : 'rows'}`,
      `by ${levelName}`,
    ].filter((part): part is string => part !== null),
  )
</script>

<p class="numeric flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
  {#each parts as part, index (part)}
    {#if index > 0}<span class="text-faint" aria-hidden="true">·</span>{/if}
    <span class:text-text={index === 0} class:text-subtle={index > 0}>{part}</span>
  {/each}
</p>
