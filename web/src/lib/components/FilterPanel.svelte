<script lang="ts">
  import { createQuery } from '@tanstack/svelte-query'
  import RotateCcwIcon from '@lucide/svelte/icons/rotate-ccw'
  import XIcon from '@lucide/svelte/icons/x'
  import { Button } from '$lib/components/ui/button'
  import { filterOptionsQuery, zoneOptionsQuery, type ListFilter } from '$lib/api/queries'
  import { FILTER_LABELS } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'
  import OptionSelect from './OptionSelect.svelte'

  let { allowed }: { allowed: string[] } = $props()

  const FIRST_DAY = '2025-01-01'
  const LAST_DAY = '2025-12-31'

  const ANY_LABELS: Record<ListFilter, string> = {
    borough: 'All boroughs',
    payment_type: 'Any payment method',
    vendor: 'Any meter company',
    rate_code: 'Any fare rate',
  }
  const LIST_FILTERS: ListFilter[] = ['borough', 'payment_type', 'vendor', 'rate_code']

  const boroughs = createQuery(() => filterOptionsQuery('borough'))
  const paymentTypes = createQuery(() => filterOptionsQuery('payment_type'))
  const vendors = createQuery(() => filterOptionsQuery('vendor'))
  const rateCodes = createQuery(() => filterOptionsQuery('rate_code'))
  const lists = { borough: boroughs, payment_type: paymentTypes, vendor: vendors, rate_code: rateCodes }

  const zones = createQuery(() => ({
    ...zoneOptionsQuery(view.filters.borough),
    enabled: allowed.includes('zone'),
  }))

  function optionsFor(filter: ListFilter) {
    return (lists[filter].data ?? []).map((option) => ({
      value: String(option.id),
      label: option.label,
    }))
  }

  const zoneOptions = $derived(
    (zones.data ?? []).map((zone) => ({
      value: String(zone.id),
      label: view.filters.borough || !zone.borough ? zone.label : `${zone.label} (${zone.borough})`,
    })),
  )

  function labelFor(name: string, value: string): string {
    if (name === 'zone') return zoneOptions.find((option) => option.value === value)?.label ?? value
    if (name in lists) {
      return optionsFor(name as ListFilter).find((option) => option.value === value)?.label ?? value
    }
    return value
  }

  const active = $derived(
    Object.entries(view.filters).filter(([name]) => allowed.includes(name)),
  )

  function setBorough(value: string | null) {
    view.setFilter('borough', value)
    if (view.filters.zone) view.setFilter('zone', null)
  }

  function setDate(name: 'date_from' | 'date_to', value: string) {
    view.setFilter(name, value || null)
  }
</script>

<section aria-label="Filters" class="panel flex flex-col gap-4 p-6">
  <div class="flex items-center justify-between gap-3">
    <h2 class="eyebrow">Filters</h2>
    <Button
      variant="ghost"
      size="sm"
      disabled={active.length === 0 && view.trail.length === 0}
      onclick={() => view.resetFilters()}
    >
      <RotateCcwIcon />
      Reset
    </Button>
  </div>

  <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
    {#if allowed.includes('date_from')}
      <div class="flex flex-col gap-1.5">
        <label for="filter-date-from" class="eyebrow">{FILTER_LABELS.date_from}</label>
        <input
          id="filter-date-from"
          type="date"
          min={FIRST_DAY}
          max={view.filters.date_to ?? LAST_DAY}
          value={view.filters.date_from ?? ''}
          onchange={(event) => setDate('date_from', event.currentTarget.value)}
          class="numeric h-10 rounded-xl border border-input bg-hl-low px-3 text-sm text-text"
        />
      </div>
    {/if}
    {#if allowed.includes('date_to')}
      <div class="flex flex-col gap-1.5">
        <label for="filter-date-to" class="eyebrow">{FILTER_LABELS.date_to}</label>
        <input
          id="filter-date-to"
          type="date"
          min={view.filters.date_from ?? FIRST_DAY}
          max={LAST_DAY}
          value={view.filters.date_to ?? ''}
          onchange={(event) => setDate('date_to', event.currentTarget.value)}
          class="numeric h-10 rounded-xl border border-input bg-hl-low px-3 text-sm text-text"
        />
      </div>
    {/if}
    {#each LIST_FILTERS as filter (filter)}
      {#if allowed.includes(filter)}
        <OptionSelect
          id={`filter-${filter}`}
          label={FILTER_LABELS[filter]}
          value={view.filters[filter]}
          options={optionsFor(filter)}
          anyLabel={ANY_LABELS[filter]}
          loading={lists[filter].isPending}
          disabled={lists[filter].isError}
          onChange={(value) =>
            filter === 'borough' ? setBorough(value) : view.setFilter(filter, value)}
        />
      {/if}
      {#if filter === 'borough' && allowed.includes('zone')}
        <OptionSelect
          id="filter-zone"
          label={FILTER_LABELS.zone}
          value={view.filters.zone}
          options={zoneOptions}
          anyLabel="All zones"
          loading={zones.isPending}
          disabled={zones.isError}
          onChange={(value) => view.setFilter('zone', value)}
        />
      {/if}
    {/each}
  </div>

  {#if active.length > 0}
    <ul class="flex flex-wrap gap-2" aria-label="Active filters">
      {#each active as [name, value] (name)}
        <li>
          <button
            type="button"
            class="badge-tone cursor-pointer transition-opacity duration-150 hover:opacity-80"
            style:--tone="var(--iris)"
            onclick={() => view.setFilter(name, null)}
            aria-label={`Remove filter ${FILTER_LABELS[name] ?? name}`}
          >
            {FILTER_LABELS[name] ?? name}: {labelFor(name, value)}
            <XIcon class="size-3" aria-hidden="true" />
          </button>
        </li>
      {/each}
    </ul>
  {/if}
</section>
