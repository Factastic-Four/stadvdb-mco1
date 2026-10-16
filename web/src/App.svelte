<script lang="ts">
  import { createQuery, keepPreviousData, useQueryClient } from '@tanstack/svelte-query'
  import { reportListQuery, reportQuery, zoneOptionsQuery } from '$lib/api/queries'
  import type { QueryParameters } from '$lib/api/client'
  import AppShell from '$lib/components/AppShell.svelte'
  import EmptyState from '$lib/components/EmptyState.svelte'
  import ErrorState from '$lib/components/ErrorState.svelte'
  import FilterPanel from '$lib/components/FilterPanel.svelte'
  import LoadingState from '$lib/components/LoadingState.svelte'
  import PageHeader from '$lib/components/PageHeader.svelte'
  import ReportNav from '$lib/components/ReportNav.svelte'
  import DrillBar from '$lib/components/DrillBar.svelte'
  import ExportMenu from '$lib/components/ExportMenu.svelte'
  import ReportChart from '$lib/components/ReportChart.svelte'
  import ResultsTable from '$lib/components/ResultsTable.svelte'
  import { drillTarget, type DrillTarget, type RowRecord } from '$lib/reports/drill'
  import SqlSheet from '$lib/components/SqlSheet.svelte'
  import ResultsSummary from '$lib/components/ResultsSummary.svelte'
  import CodeIcon from '@lucide/svelte/icons/code'
  import { Button } from '$lib/components/ui/button'
  import { levelLabel, presentationFor } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'

  const queryClient = useQueryClient()
  const reports = createQuery(() => reportListQuery())

  // A retry after an outage also refreshes the filter lists that failed with it.
  const retryFailed = () =>
    queryClient.refetchQueries({ predicate: (query) => query.state.status === 'error' })

  $effect(() => {
    const first = reports.data?.find((report) => report.available)
    if (first) view.ensureReport(first.id)
  })

  const current = $derived(reports.data?.find((report) => report.id === view.report))
  const presentation = $derived(current ? presentationFor(current.id, current.title) : null)
  const level = $derived(
    current && view.level && current.levels.includes(view.level) ? view.level : current?.default_level,
  )

  const parameters = $derived.by((): QueryParameters => {
    if (!current) return {}
    const allowed = Object.entries(view.filters).filter(([name]) => current.filters.includes(name))
    return { level, ...Object.fromEntries(allowed) }
  })

  const results = createQuery(() => ({
    ...reportQuery(view.report ?? '', parameters),
    enabled: Boolean(current?.available),
    placeholderData: keepPreviousData,
  }))

  const zones = createQuery(() => zoneOptionsQuery(undefined))

  function drillFor(row: RowRecord): DrillTarget | null {
    if (!current || !results.data || results.isPlaceholderData) return null
    return drillTarget({
      reportId: current.id,
      level: results.data.level,
      nextLevel: results.data.next_level,
      row,
      filters: view.filters,
      zones: zones.data ?? [],
    })
  }

  function drillHint(target: DrillTarget): string {
    const plural = presentation?.levels[target.level]?.plural ?? target.level
    return `Show ${plural} in ${target.label}`
  }

  let sqlOpen = $state(false)
  let chartHandle = $state<ReportChart>()
  let resultActions = $state<HTMLElement | null>(null)
</script>

<AppShell>
  {#snippet nav(close: () => void)}
    {#if reports.isPending}
      <LoadingState rows={5} />
    {:else if reports.isError}
      <ErrorState error={reports.error} onRetry={() => reports.refetch()} />
    {:else}
      <ReportNav
        reports={reports.data}
        current={view.report}
        onSelect={(id) => {
          view.selectReport(id)
          close()
        }}
      />
    {/if}
  {/snippet}

  {#if reports.isError}
    <ErrorState error={reports.error} onRetry={() => reports.refetch()} />
  {:else if !current || !presentation || !level}
    <LoadingState rows={8} />
  {:else}
    {#key current.id}
      <PageHeader
        eyebrow={current.operation}
        title={presentation.title}
        subhead={presentation.question}
      />
    {/key}

    <FilterPanel allowed={current.filters} />

    <section aria-label="Results" class="panel flex flex-col gap-4 p-6">
      <div class="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
        <div class="flex min-w-0 flex-col gap-2">
          <h2 class="eyebrow">Results</h2>
          {#if results.data && results.data.rows.length > 0}
            <ResultsSummary data={results.data} levelName={levelLabel(presentation, level)} />
          {:else}
            <p class="numeric text-sm text-subtle">by {levelLabel(presentation, level)}</p>
          {/if}
        </div>
        <div class="flex items-center gap-2" bind:this={resultActions}>
          {#if results.isFetching && results.data}
            <span class="numeric text-xs text-subtle" role="status">Updating…</span>
          {/if}
          {#if results.data && results.data.rows.length > 0}
            <ExportMenu
              data={results.data}
              {presentation}
              operation={current.operation}
              levelName={levelLabel(presentation, level)}
              filters={Object.fromEntries(
                Object.entries(view.filters).filter(([name]) => current.filters.includes(name)),
              )}
              chart={chartHandle}
              anchor={resultActions}
            />
          {/if}
          <Button variant="outline" size="sm" onclick={() => (sqlOpen = true)}>
            <CodeIcon />
            SQL
          </Button>
        </div>
      </div>

      <DrillBar
        {presentation}
        levels={current.levels}
        {level}
        defaultLevel={current.default_level}
      />

      {#if results.isError}
        <ErrorState error={results.error} onRetry={retryFailed} onReset={() => view.resetFilters()} />
      {:else if results.isPending}
        <LoadingState />
      {:else if results.data.rows.length === 0}
        <EmptyState onAction={() => view.resetFilters()} />
      {:else}
        <div class:opacity-60={results.isPlaceholderData} class="flex flex-col gap-6 transition-opacity">
          <ReportChart
            bind:this={chartHandle}
            data={results.data}
            canDrill={(row) => drillFor(row) !== null}
            onRow={(row) => {
              const target = drillFor(row)
              if (target) view.drill(target.label, target.level, target.filters)
            }}
          />
          <ResultsTable
            data={results.data}
            {presentation}
            {drillFor}
            {drillHint}
            onDrill={(target) => view.drill(target.label, target.level, target.filters)}
          />
        </div>
      {/if}
      <p class="voice text-faint">{presentation.operationNote}</p>
    </section>

    <SqlSheet
      bind:open={sqlOpen}
      reportId={current.id}
      title={presentation.title}
      {parameters}
    />
  {/if}
</AppShell>
