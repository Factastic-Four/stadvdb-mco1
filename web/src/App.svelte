<script lang="ts">
  import { createQuery, useQueryClient } from '@tanstack/svelte-query'
  import { reportListQuery, reportQuery, zoneOptionsQuery } from '$lib/api/queries'
  import type { QueryParameters } from '$lib/api/client'
  import AppShell from '$lib/components/AppShell.svelte'
  import EmptyState from '$lib/components/EmptyState.svelte'
  import ErrorState from '$lib/components/ErrorState.svelte'
  import FilterPanel from '$lib/components/FilterPanel.svelte'
  import LoadingState from '$lib/components/LoadingState.svelte'
  import PageHeader from '$lib/components/PageHeader.svelte'
  import ReportNav from '$lib/components/ReportNav.svelte'
  import LevelToggle from '$lib/components/LevelToggle.svelte'
  import ExportMenu from '$lib/components/ExportMenu.svelte'
  import MapView from '$lib/components/MapView.svelte'
  import ReportChart from '$lib/components/ReportChart.svelte'
  import ViewToggle from '$lib/components/ViewToggle.svelte'
  import { hasMap, isMapLevel } from '$lib/charts/zone-map'
  import ResultsTable from '$lib/components/ResultsTable.svelte'
  import { drillTarget, type DrillTarget, type RowRecord } from '$lib/reports/drill'
  import { spotlight } from '$lib/motion/anime'
  import QueryStatus from '$lib/components/QueryStatus.svelte'
  import { timing, timingKey } from '$lib/state/timing.svelte'
  import { queryVersion } from '$lib/state/version.svelte'
  import VersionSelect from '$lib/components/VersionSelect.svelte'
  import ResultsSkeleton from '$lib/components/ResultsSkeleton.svelte'
  import type { ReportResponse } from '$lib/api/schemas'
  import ChartLegend from '$lib/components/ChartLegend.svelte'
  import ZoneDetail from '$lib/components/ZoneDetail.svelte'
  import ZoneRanking from '$lib/components/ZoneRanking.svelte'
  import type { ChartLegendSpec } from '$lib/charts/options'
  import type { MapSide } from '$lib/charts/zone-map'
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
    return { level, ...Object.fromEntries(allowed), version: queryVersion.selected }
  })

  const results = createQuery(() => ({
    ...reportQuery(view.report ?? '', parameters),
    enabled: Boolean(current?.available),
    placeholderData: (previous: ReportResponse | undefined, previousQuery: { queryKey: readonly unknown[] } | undefined) => {
      const previousParameters = previousQuery?.queryKey[2] as QueryParameters | undefined
      const sameView =
        previousQuery?.queryKey[1] === view.report && previousParameters?.level === parameters.level
      return sameView ? previous : undefined
    },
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
  let mapHandle = $state<MapView>()
  const queryTiming = $derived(
    current ? timing.entries[timingKey(current.id, parameters)] : undefined,
  )
  let viewStarted = 0
  $effect(() => {
    void [view.report, parameters]
    viewStarted = performance.now()
  })
  const cached = $derived(
    !results.isFetching && queryTiming !== undefined && queryTiming.finishedAt < viewStarted,
  )
  let hoveredKey = $state<string | null>(null)
  let hoveredZone = $state<string | null>(null)
  let legend = $state.raw<ChartLegendSpec | null>(null)
  let mapSide = $state.raw<MapSide | null>(null)
  const mapAvailable = $derived(current ? hasMap(current.id) : false)
  const mapActive = $derived(mapAvailable && view.display === 'map')
  const boroughMap = $derived(level === 'borough')

  function drillPlace(place: string) {
    const row = results.data?.rows
      .map((cells) => Object.fromEntries((results.data?.columns ?? []).map((name, index) => [name, cells[index]])))
      .find((record) => record.label === place)
    const target = row ? drillFor(row) : null
    if (target) view.drill(target.label, target.level, target.filters)
  }

  function pickPlace(place: string | null) {
    if (boroughMap) {
      if (place) drillPlace(place)
      return
    }
    view.setFilter('zone', place)
  }
  const exportHandle = $derived(mapActive ? mapHandle : chartHandle)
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
    <PageHeader
      operation={current.operation}
      {presentation}
      {level}
      defaultLevel={current.default_level}
    >
      <div class="flex items-center gap-1" bind:this={resultActions}>
        {#if mapAvailable}
          <ViewToggle />
        {/if}
        <QueryStatus
          fetching={results.isFetching}
          milliseconds={queryTiming?.milliseconds ?? null}
          serverMilliseconds={results.data ? results.data.query_ms : null}
          rows={results.data ? results.data.rows.length : null}
          {cached}
          version={results.data ? results.data.version : null}
          requestedVersion={results.data ? results.data.requested_version : null}
        />
        {#if results.data && results.data.rows.length > 0}
          <ExportMenu
            data={results.data}
            {presentation}
            filters={Object.fromEntries(
              Object.entries(view.filters).filter(([name]) => current.filters.includes(name)),
            )}
            chart={exportHandle}
            anchor={resultActions}
          />
        {/if}
        <Button
          variant="ghost"
          size="sm"
          class="text-muted-foreground"
          aria-label="Show SQL"
          onclick={() => (sqlOpen = true)}
        >
          <CodeIcon />
          <span class="hidden sm:inline">SQL</span>
        </Button>
      </div>
    </PageHeader>

    <div class="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-border/50 px-4 py-2">
      <FilterPanel allowed={current.filters} />
      <LevelToggle {presentation} levels={current.levels} {level} />
      <VersionSelect current={results.data ? results.data.requested_version : null} />
    </div>

    <section aria-label="Results" class="relative flex min-h-0 flex-1 flex-col">
      {#if results.isFetching}
        <div class="progress-bar" role="progressbar" aria-label="Loading results"></div>
      {/if}
      {#if results.isError}
        <div class="overflow-auto p-4">
          <ErrorState error={results.error} onRetry={retryFailed} onReset={() => view.resetFilters()} />
        </div>
      {:else if results.isPending}
        <ResultsSkeleton />
      {:else if results.data.rows.length === 0}
        <div class="overflow-auto p-4"><EmptyState onAction={() => view.resetFilters()} /></div>
      {:else}
        <div
          class:opacity-60={results.isPlaceholderData}
          class="flex min-h-0 flex-1 flex-col overflow-y-auto transition-opacity workspace:overflow-hidden"
        >
          <div
            class="flex flex-none flex-col border-b border-border/50 workspace:h-[52dvh] workspace:min-h-[22rem] xl:flex-row xl:workspace:h-[45dvh]"
          >
            <aside
              class="flex shrink-0 flex-col gap-4 border-b border-border/50 p-3 xl:w-64 xl:p-4 xl:overflow-y-auto xl:border-r xl:border-b-0"
            >
              <ResultsSummary data={results.data} levelName={levelLabel(presentation, level)} />
              <p class="voice hidden text-faint xl:block">{presentation.operationNote}</p>
            </aside>

            <div class="flex min-h-0 min-w-0 flex-1 flex-col md:flex-row">
            <div use:spotlight class="spotlight relative h-96 min-w-0 flex-none p-3 md:p-4 md:h-auto md:min-h-72 md:min-h-0 md:flex-1">
              {#if mapActive && isMapLevel(level)}
                {#key level}
                  <MapView
                    bind:this={mapHandle}
                    bind:hoveredId={hoveredZone}
                    bind:side={mapSide}
                    data={results.data}
                    {presentation}
                    {level}
                    selected={boroughMap ? undefined : view.filters.zone}
                    focusBorough={boroughMap ? undefined : view.filters.borough}
                    onZone={pickPlace}
                  />
                {/key}
              {:else}
                <ReportChart
                  bind:this={chartHandle}
                  bind:hoveredKey
                  bind:legend
                  data={results.data}
                  canDrill={(row) => drillFor(row) !== null}
                  onRow={(row) => {
                    const target = drillFor(row)
                    if (target) view.drill(target.label, target.level, target.filters)
                  }}
                />
              {/if}
            </div>

            {#if mapActive && mapSide}
              <aside
                class="flex shrink-0 flex-col gap-6 border-t border-border/50 p-4 md:w-60 md:overflow-y-auto md:border-t-0 md:border-l xl:w-72 2xl:w-80"
              >
                {#if mapSide.detail}
                  <ZoneDetail
                    zone={mapSide.detail.zone}
                    borough={mapSide.detail.borough}
                    stats={mapSide.detail.stats}
                    onClear={() => view.setFilter('zone', null)}
                  />
                {/if}
                {#if mapSide.ranking.length > 0}
                  <ZoneRanking
                    title={mapSide.title}
                    items={mapSide.ranking}
                    selected={boroughMap ? undefined : view.filters.zone}
                    bind:hoveredId={hoveredZone}
                    onSelect={(id) => pickPlace(id === view.filters.zone ? null : id)}
                  />
                {/if}
              </aside>
            {:else if !mapActive && legend}
              <aside
                class="shrink-0 border-t border-border/50 p-4 md:w-60 md:overflow-y-auto md:border-t-0 md:border-l xl:w-72 2xl:w-80"
              >
                <ChartLegend
                  {legend}
                  bind:hoveredKey
                  canSelect={(index) => {
                    const row = chartHandle?.rowAt(index)
                    return row ? drillFor(row) !== null : false
                  }}
                  onSelect={(index) => {
                    const row = chartHandle?.rowAt(index)
                    const target = row ? drillFor(row) : null
                    if (target) view.drill(target.label, target.level, target.filters)
                  }}
                />
              </aside>
            {/if}
            </div>
          </div>

          <div class="relative flex max-h-[36rem] min-h-96 flex-col bg-background workspace:max-h-none workspace:min-h-0 workspace:flex-1">
            <ResultsTable
              data={results.data}
              {presentation}
              {drillFor}
              {drillHint}
              onDrill={(target) => view.drill(target.label, target.level, target.filters)}
            />
          </div>
        </div>
      {/if}
    </section>

    <SqlSheet
      bind:open={sqlOpen}
      reportId={current.id}
      title={presentation.title}
      {parameters}
      serverMilliseconds={results.data ? results.data.query_ms : null}
      resultVersion={results.data ? results.data.version : null}
      requestedVersion={results.data ? results.data.requested_version : null}
    />
  {/if}
</AppShell>
