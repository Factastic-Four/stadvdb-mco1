<script lang="ts">
  import { createQuery } from '@tanstack/svelte-query'
  import CalendarIcon from '@lucide/svelte/icons/calendar'
  import ChevronDownIcon from '@lucide/svelte/icons/chevron-down'
  import ListFilterIcon from '@lucide/svelte/icons/list-filter'
  import RotateCcwIcon from '@lucide/svelte/icons/rotate-ccw'
  import XIcon from '@lucide/svelte/icons/x'
  import { Button, buttonVariants } from '$lib/components/ui/button'
  import * as DropdownMenu from '$lib/components/ui/dropdown-menu'
  import * as Popover from '$lib/components/ui/popover'
  import { filterOptionsQuery, zoneOptionsQuery, type ListFilter } from '$lib/api/queries'
  import { FILTER_LABELS } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'

  let { allowed }: { allowed: string[] } = $props()

  const FIRST_DAY = '2025-01-01'
  const LAST_DAY = '2025-12-31'
  const CHOICE_ORDER = ['taxi_type', 'borough', 'zone', 'payment_type', 'vendor', 'rate_code']
  const ALL = 'all'
  const NOT_RECORDED_TAXI_TYPE = '-1'
  const DATE_FILTERS = ['date_from', 'date_to']

  const boroughs = createQuery(() => filterOptionsQuery('borough'))
  const paymentTypes = createQuery(() => filterOptionsQuery('payment_type'))
  const vendors = createQuery(() => filterOptionsQuery('vendor'))
  const rateCodes = createQuery(() => filterOptionsQuery('rate_code'))
  const taxiTypes = createQuery(() => filterOptionsQuery('taxi_type'))
  const lists = {
    borough: boroughs,
    payment_type: paymentTypes,
    vendor: vendors,
    rate_code: rateCodes,
    taxi_type: taxiTypes,
  }

  const zones = createQuery(() => ({
    ...zoneOptionsQuery(view.filters.borough),
    enabled: allowed.includes('zone'),
  }))

  function optionsFor(filter: ListFilter) {
    return (lists[filter].data ?? [])
      .map((option) => ({ value: String(option.id), label: option.label }))
      .filter((option) => filter !== 'taxi_type' || option.value !== NOT_RECORDED_TAXI_TYPE)
  }

  const zoneOptions = $derived(
    (zones.data ?? []).map((zone) => ({
      value: String(zone.id),
      label: view.filters.borough || !zone.borough ? zone.label : `${zone.label} (${zone.borough})`,
    })),
  )

  function optionsOf(name: string) {
    if (name === 'zone') return zoneOptions
    return name in lists ? optionsFor(name as ListFilter) : []
  }

  function labelFor(name: string, value: string): string {
    return optionsOf(name).find((option) => option.value === value)?.label ?? value
  }

  const choiceFilters = $derived(CHOICE_ORDER.filter((name) => allowed.includes(name)))
  const hasDateFilters = $derived(DATE_FILTERS.some((name) => allowed.includes(name)))
  const active = $derived(
    Object.entries(view.filters).filter(
      ([name]) => allowed.includes(name) && !DATE_FILTERS.includes(name),
    ),
  )
  const dateActive = $derived(
    hasDateFilters && Boolean(view.filters.date_from || view.filters.date_to),
  )
  const anyActive = $derived(active.length > 0 || dateActive)

  const dayFormat = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' })
  const day = (value: string) => dayFormat.format(new Date(`${value}T00:00:00Z`))

  const dateLabel = $derived.by(() => {
    const from = view.filters.date_from
    const to = view.filters.date_to
    if (from && to) return `${day(from)} – ${day(to)}`
    if (from) return `From ${day(from)}`
    if (to) return `Until ${day(to)}`
    return ''
  })

  function choose(name: string, value: string) {
    if (!value) return
    if (name === 'taxi_type' && value === ALL) {
      view.setFilter('taxi_type', null)
      return
    }
    if (name === 'borough') {
      view.setFilter('borough', value)
      if (view.filters.zone) view.setFilter('zone', null)
    } else {
      view.setFilter(name, value)
    }
  }

  function setDate(name: 'date_from' | 'date_to', value: string) {
    view.setFilter(name, value || null)
  }

  function addDateRange() {
    view.setFilter('date_from', FIRST_DAY)
    view.setFilter('date_to', LAST_DAY)
  }

  function clearDates() {
    view.setFilter('date_from', null)
    view.setFilter('date_to', null)
  }
</script>

{#snippet choices(name: string)}
  {@const loaded = optionsOf(name)}
  {@const options = name === 'taxi_type' && loaded.length > 0 ? [{ value: ALL, label: 'All' }, ...loaded] : loaded}
  <div class="max-h-72 overflow-y-auto">
    {#if options.length === 0}
      <DropdownMenu.Item disabled>Loading…</DropdownMenu.Item>
    {:else}
      <DropdownMenu.RadioGroup
        value={view.filters[name] ?? (name === 'taxi_type' ? ALL : '')}
        onValueChange={(value) => choose(name, value)}
      >
        {#each options as option (option.value)}
          <DropdownMenu.RadioItem value={option.value} closeOnSelect>
            {option.label}
          </DropdownMenu.RadioItem>
        {/each}
      </DropdownMenu.RadioGroup>
    {/if}
  </div>
{/snippet}

<div role="group" aria-label="Filters" class="flex min-w-0 flex-wrap items-center gap-2">
  {#if choiceFilters.length > 0 || (hasDateFilters && !dateActive)}
    <DropdownMenu.Root>
      <DropdownMenu.Trigger class={buttonVariants({ variant: 'ghost', size: 'sm' })}>
        <ListFilterIcon />
        Filter
      </DropdownMenu.Trigger>
      <DropdownMenu.Content align="start" class="w-52">
        {#if hasDateFilters && !dateActive}
          <DropdownMenu.Item onSelect={addDateRange}>
            <CalendarIcon /> Pickup dates
          </DropdownMenu.Item>
        {/if}
        {#each choiceFilters as name (name)}
          <DropdownMenu.Sub>
            <DropdownMenu.SubTrigger>{FILTER_LABELS[name]}</DropdownMenu.SubTrigger>
            <DropdownMenu.SubContent class="w-56">
              {@render choices(name)}
            </DropdownMenu.SubContent>
          </DropdownMenu.Sub>
        {/each}
      </DropdownMenu.Content>
    </DropdownMenu.Root>
  {/if}

  {#if dateActive}
    <span class="chip">
      <Popover.Root>
        <Popover.Trigger class="chip-label" aria-label="Edit date range">
          <CalendarIcon class="size-3.5 text-subtle" aria-hidden="true" />
          <span class="numeric">{dateLabel}</span>
        </Popover.Trigger>
        <Popover.Content align="start" class="w-64">
          {#if allowed.includes('date_from')}
            <label class="flex flex-col gap-1.5">
              <span class="eyebrow">{FILTER_LABELS.date_from}</span>
              <input
                type="date"
                min={FIRST_DAY}
                max={view.filters.date_to ?? LAST_DAY}
                value={view.filters.date_from ?? ''}
                onchange={(event) => setDate('date_from', event.currentTarget.value)}
                class="numeric h-9 rounded-sm border border-input bg-hl-low px-3 text-sm text-text"
              />
            </label>
          {/if}
          {#if allowed.includes('date_to')}
            <label class="flex flex-col gap-1.5">
              <span class="eyebrow">{FILTER_LABELS.date_to}</span>
              <input
                type="date"
                min={view.filters.date_from ?? FIRST_DAY}
                max={LAST_DAY}
                value={view.filters.date_to ?? ''}
                onchange={(event) => setDate('date_to', event.currentTarget.value)}
                class="numeric h-9 rounded-sm border border-input bg-hl-low px-3 text-sm text-text"
              />
            </label>
          {/if}
        </Popover.Content>
      </Popover.Root>
      <button type="button" class="chip-remove" aria-label="Remove date range" onclick={clearDates}>
        <XIcon class="size-3" aria-hidden="true" />
      </button>
    </span>
  {/if}

  {#each active as [name, value] (name)}
    <span class="chip">
      <DropdownMenu.Root>
        <DropdownMenu.Trigger class="chip-label" aria-label={`Change ${FILTER_LABELS[name] ?? name}`}>
          <span class="text-subtle">{FILTER_LABELS[name] ?? name}:</span>
          <span class="max-w-40 truncate">{labelFor(name, value)}</span>
          <ChevronDownIcon class="size-3 text-faint" aria-hidden="true" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Content align="start" class="w-56">
          {@render choices(name)}
        </DropdownMenu.Content>
      </DropdownMenu.Root>
      <button
        type="button"
        class="chip-remove"
        aria-label={`Remove filter ${FILTER_LABELS[name] ?? name}`}
        onclick={() => view.setFilter(name, null)}
      >
        <XIcon class="size-3" aria-hidden="true" />
      </button>
    </span>
  {/each}

  {#if anyActive}
    <Button variant="ghost" size="sm" class="text-subtle" onclick={() => view.resetFilters()}>
      <RotateCcwIcon />
      Reset
    </Button>
  {/if}
</div>

<style>
  .chip {
    display: inline-flex;
    align-items: center;
    height: 1.75rem;
    border-radius: 4px;
    overflow: hidden;
    border: 1px solid var(--border);
    background: color-mix(in srgb, var(--muted) 40%, transparent);
    font-size: 0.75rem;
  }
  .chip :global(.chip-label) {
    display: inline-flex;
    align-items: center;
    gap: 0.375rem;
    height: 100%;
    padding-left: 0.625rem;
    border-radius: 0;
    color: var(--text);
    cursor: pointer;
    transition: background-color 150ms;
  }
  .chip :global(.chip-label:hover) {
    background: color-mix(in srgb, var(--hl-med) 40%, transparent);
  }
  .chip-remove {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    padding: 0 0.5rem 0 0.375rem;
    border-radius: 0;
    color: var(--subtle);
    cursor: pointer;
    transition:
      color 150ms,
      background-color 150ms;
  }
  .chip-remove:hover {
    color: var(--text);
    background: color-mix(in srgb, var(--hl-med) 40%, transparent);
  }
</style>
