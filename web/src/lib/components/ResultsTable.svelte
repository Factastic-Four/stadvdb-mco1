<script lang="ts">
  import ArrowDownIcon from '@lucide/svelte/icons/arrow-down'
  import ArrowUpIcon from '@lucide/svelte/icons/arrow-up'
  import ChevronLeftIcon from '@lucide/svelte/icons/chevron-left'
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import SearchIcon from '@lucide/svelte/icons/search'
  import {
    createSortedRowModel,
    createTable,
    rowSortingFeature,
    sortFns,
    tableFeatures,
    type ColumnDef,
  } from '@tanstack/svelte-table'
  import { staggerRows } from '$lib/motion/anime'
  import { Button } from '$lib/components/ui/button'
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import * as Tooltip from '$lib/components/ui/tooltip'
  import type { ReportResponse } from '$lib/api/schemas'
  import {
    columnSpec,
    formatCell,
    isNumericFormat,
    type ReportPresentation,
  } from '$lib/reports/catalog'
  import type { DrillTarget, RowRecord } from '$lib/reports/drill'
  import { groupRows, matchesSearch, paginate, type PageSize } from '$lib/reports/paging'

  let {
    data,
    presentation,
    drillFor,
    drillHint,
    onDrill,
  }: {
    data: ReportResponse
    presentation: ReportPresentation
    drillFor: (row: RowRecord) => DrillTarget | null
    drillHint: (target: DrillTarget) => string
    onDrill: (target: DrillTarget) => void
  } = $props()

  const SEARCH_THRESHOLD_ROWS = 30
  const HOUR_COLUMN = /^h\d{2}$/

  const records = $derived(
    data.rows.map((cells) => Object.fromEntries(data.columns.map((name, index) => [name, cells[index]]))),
  )
  const columns = $derived(
    data.columns
      .map((name) => ({ name, spec: columnSpec(presentation, name) }))
      .filter((column) => !column.spec.hidden),
  )
  const stickyLabel = $derived(columns.some((column) => HOUR_COLUMN.test(column.name)))
  const textColumns = $derived(
    columns.filter((column) => !isNumericFormat(column.spec.format)).map((column) => column.name),
  )

  const detailType = $derived(presentation.detailRowType?.(data.level))
  const hasSubtotals = $derived(detailType !== undefined && data.columns.includes('row_type'))
  const isDetail = (row: RowRecord) => !hasSubtotals || row.row_type === detailType

  const features = tableFeatures({ rowSortingFeature, sortedRowModel: createSortedRowModel(), sortFns })

  const table = createTable({
    features,
    get data() {
      return records
    },
    get columns(): ColumnDef<typeof features, RowRecord>[] {
      return columns.map((column) => ({
        id: column.name,
        accessorFn: (row: RowRecord) => row[column.name],
        header: column.spec.label,
        sortFn: isNumericFormat(column.spec.format) ? 'basic' : 'alphanumeric',
        sortUndefined: 'last',
        sortDescFirst: isNumericFormat(column.spec.format),
        enableSorting: !hasSubtotals,
      }))
    },
    initialState: { sorting: [] },
  })

  let query = $state('')
  let pageSize = $state<PageSize>('all')
  let pageIndex = $state(0)

  $effect(() => {
    void data.report
    void data.level
    query = ''
    pageIndex = 0
    table.resetSorting(true)
  })

  const sortedRecords = $derived(table.getRowModel().rows.map((row) => row.original))
  const visibleRecords = $derived(sortedRecords.filter((row) => matchesSearch(row, textColumns, query)))
  const pages = $derived(paginate(groupRows(visibleRecords, isDetail, hasSubtotals), pageSize, isDetail))
  const currentPage = $derived(Math.min(pageIndex, pages.length - 1))
  const pageRows = $derived(pages[currentPage].flat())
  const shownDetails = $derived(pageRows.filter(isDetail).length)
  const totalDetails = $derived(visibleRecords.filter(isDetail).length)
  const firstShown = $derived(
    pages.slice(0, currentPage).reduce((count, page) => count + page.flat().filter(isDetail).length, 0),
  )

  const hourMaximum = $derived(
    Math.max(
      1,
      ...visibleRecords.flatMap((row) =>
        Object.entries(row)
          .filter(([name, value]) => HOUR_COLUMN.test(name) && typeof value === 'number')
          .map(([, value]) => value as number),
      ),
    ),
  )

  const footer = $derived(
    columns.some((column) => typeof data.totals[column.name] === 'number') ? data.totals : null,
  )

  let root: HTMLDivElement
  let barHeight = $state(0)
  let viewWidth = $state<number>()

  function scrollParent(element: HTMLElement): HTMLElement | null {
    for (let node = element.parentElement; node; node = node.parentElement) {
      if (/(auto|scroll)/.test(getComputedStyle(node).overflowY)) return node
    }
    return null
  }

  // A wide table scrolls the results area sideways; the page bar keeps to the
  // visible width so its controls stay on screen.
  $effect(() => {
    const scroller = scrollParent(root)
    if (!scroller) return
    const observer = new ResizeObserver(() => (viewWidth = scroller.clientWidth))
    observer.observe(scroller)
    return () => observer.disconnect()
  })

  function setPageSize(value: string) {
    if (!value) return
    pageSize = value === 'all' ? 'all' : (Number(value) as PageSize)
    pageIndex = 0
  }

  // The table grows with its page and the results area scrolls, so a new page
  // would otherwise open where the last one ended.
  function goToPage(index: number) {
    pageIndex = index
    const scroller = scrollParent(root)
    if (scroller && root.getBoundingClientRect().top < scroller.getBoundingClientRect().top) {
      root.scrollIntoView({ block: 'start' })
    }
  }

  function heat(name: string, value: unknown): string | undefined {
    if (!HOUR_COLUMN.test(name) || typeof value !== 'number' || value === 0) return undefined
    const share = Math.round((value / hourMaximum) * 45)
    return `color-mix(in srgb, var(--iris) ${share}%, transparent)`
  }

  // Tooltip triggers carry type="button", which is not valid on a table row.
  function rowTriggerProps(props: Record<string, unknown>): Record<string, unknown> {
    const { type: _buttonType, ...rest } = props
    return rest
  }

  function subtotalLabel(row: RowRecord): string {
    return row.row_type === 'grand_total' ? 'Grand total' : 'Subtotal'
  }

  function activate(target: DrillTarget | null, event: KeyboardEvent | MouseEvent) {
    if (!target) return
    if (event instanceof KeyboardEvent && event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    onDrill(target)
  }
</script>

<div bind:this={root} class="flex w-max min-w-full flex-col">
  {#if data.rows.length > SEARCH_THRESHOLD_ROWS}
    <label
      class="sticky left-0 m-2 flex h-9 w-full max-w-xs shrink-0 items-center gap-2 rounded-sm border border-input bg-hl-low px-3.5 focus-within:border-iris/60"
    >
      <SearchIcon class="size-3.5 text-subtle" aria-hidden="true" />
      <span class="sr-only">Find rows</span>
      <input
        type="search"
        bind:value={query}
        oninput={() => (pageIndex = 0)}
        placeholder={`Find a ${presentation.levels[data.level]?.label.toLowerCase() ?? 'row'}…`}
        class="w-full border-0 bg-transparent text-sm text-text outline-none placeholder:text-faint"
      />
    </label>
  {/if}

  <div class="w-full">
    <table class="w-full border-separate border-spacing-0 text-sm">
      <thead>
        {#each table.getHeaderGroups() as headerGroup (headerGroup.id)}
          <tr>
            {#each headerGroup.headers as header, index (header.id)}
              {@const spec = columnSpec(presentation, header.column.id)}
              {@const sorted = header.column.getIsSorted()}
              <th
                scope="col"
                class="sticky top-0 z-10 bg-background px-3 py-2.5 shadow-[0_2px_0_var(--color-border)] text-[11px] font-semibold tracking-wider whitespace-nowrap text-muted-foreground uppercase"
                class:text-right={isNumericFormat(spec.format)}
                class:text-left={!isNumericFormat(spec.format)}
                class:sticky-corner={index === 0 && stickyLabel}
                aria-sort={sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined}
              >
                {#if header.column.getCanSort()}
                  <button
                    type="button"
                    class="inline-flex items-center gap-1 uppercase transition-colors duration-150 hover:text-text"
                    class:text-iris={sorted}
                    onclick={header.column.getToggleSortingHandler()}
                  >
                    {spec.label}
                    {#if sorted === 'asc'}<ArrowUpIcon class="size-3" aria-hidden="true" />{/if}
                    {#if sorted === 'desc'}<ArrowDownIcon class="size-3" aria-hidden="true" />{/if}
                  </button>
                {:else}
                  <span>{spec.label}</span>
                {/if}
              </th>
            {/each}
          </tr>
        {/each}
      </thead>

      <tbody use:staggerRows={`${data.report}|${data.level}|${data.rows.length}|${currentPage}`}>
        {#each pageRows as row, rowIndex (rowIndex)}
          {@const target = drillFor(row)}
          {@const subtotal = !isDetail(row)}
          {#snippet rowCells()}
            {#each columns as column, columnIndex (column.name)}
              {@const format = column.spec.format}
              {@const value = row[column.name]}
              <td
                class="border-b border-border px-3 py-2.5 whitespace-nowrap"
                class:numeric={isNumericFormat(format)}
                class:tabular-nums={isNumericFormat(format)}
                class:text-right={isNumericFormat(format)}
                class:sticky-label={columnIndex === 0 && stickyLabel}
                style:background={heat(column.name, value)}
              >
                {#if columnIndex === 0 && subtotal}
                  <span class="flex items-center gap-2">
                    {formatCell(value, format)}
                    <span class="badge-tone" style:--tone="var(--iris)">{subtotalLabel(row)}</span>
                  </span>
                {:else if columnIndex === columns.length - 1 && target}
                  <span class="inline-flex items-center gap-1.5">
                    {formatCell(value, format)}
                    <ChevronRightIcon
                      class="size-3.5 text-faint transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-iris"
                      aria-hidden="true"
                    />
                  </span>
                {:else}
                  {formatCell(value, format)}
                {/if}
              </td>
            {/each}
          {/snippet}
          {#if target}
            <Tooltip.Root>
              <Tooltip.Trigger>
                {#snippet child({ props })}
                  <tr
                    {...rowTriggerProps(props)}
                    class="group drillable transition-colors duration-150"
                    class:subtotal
                    tabindex="0"
                    role="button"
                    aria-label={drillHint(target)}
                    onclick={(event) => activate(target, event)}
                    onkeydown={(event) => activate(target, event)}
                  >
                    {@render rowCells()}
                  </tr>
                {/snippet}
              </Tooltip.Trigger>
              <Tooltip.Content side="top" align="end" sideOffset={2}>{drillHint(target)}</Tooltip.Content>
            </Tooltip.Root>
          {:else}
            <tr class="group transition-colors duration-150" class:subtotal>
              {@render rowCells()}
            </tr>
          {/if}
        {:else}
          <tr>
            <td colspan={columns.length} class="voice px-3 py-8 text-center">
              no rows match "{query}".
            </td>
          </tr>
        {/each}
      </tbody>

      {#if footer && !hasSubtotals}
        <tfoot>
          <tr>
            {#each columns as column, columnIndex (column.name)}
              {@const value = footer[column.name]}
              <td
                class="sticky z-10 border-t-2 border-border bg-background px-3 py-3 font-semibold whitespace-nowrap"
                style:bottom={`${barHeight}px`}
                class:numeric={typeof value === 'number'}
                class:text-right={typeof value === 'number'}
                class:sticky-corner={columnIndex === 0 && stickyLabel}
              >
                {#if columnIndex === 0}
                  <span class="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">Total</span>
                {:else if typeof value === 'number'}
                  {formatCell(value, column.spec.format)}
                {/if}
              </td>
            {/each}
          </tr>
        </tfoot>
      {/if}
    </table>
  </div>

  <div
    bind:clientHeight={barHeight}
    style:width={viewWidth ? `${viewWidth}px` : undefined}
    class="sticky bottom-0 left-0 z-10 flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-border/50 bg-background/95 px-4 py-1.5 text-xs text-subtle backdrop-blur"
  >
    <p class="numeric">
      {#if pages.length > 1}
        rows {firstShown + 1}–{firstShown + shownDetails} of {totalDetails}{hasSubtotals
          ? ', with their subtotals'
          : ''}
      {:else}
        {totalDetails} rows
      {/if}
    </p>
    <div class="flex items-center gap-3">
      <div class="flex items-center gap-1.5">
        <span>Show</span>
        <ToggleGroup.Root
          type="single"
          bind:value={() => String(pageSize), setPageSize}
          size="sm"
          class="gap-0.5"
          aria-label="Rows per page"
        >
          <ToggleGroup.Item value="25" class="font-mono text-xs text-muted-foreground">25</ToggleGroup.Item>
          <ToggleGroup.Item value="50" class="font-mono text-xs text-muted-foreground">50</ToggleGroup.Item>
          <ToggleGroup.Item value="all" class="font-mono text-xs text-muted-foreground">All</ToggleGroup.Item>
        </ToggleGroup.Root>
      </div>
      {#if pages.length > 1}
        <div class="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            class="text-muted-foreground"
            disabled={currentPage === 0}
            onclick={() => goToPage(currentPage - 1)}
          >
            <ChevronLeftIcon />
            Prev
          </Button>
          <span class="numeric">{currentPage + 1} / {pages.length}</span>
          <Button
            variant="ghost"
            size="sm"
            class="text-muted-foreground"
            disabled={currentPage >= pages.length - 1}
            onclick={() => goToPage(currentPage + 1)}
          >
            Next
            <ChevronRightIcon />
          </Button>
        </div>
      {/if}
    </div>
  </div>
</div>

<style>
  tbody tr:not(.subtotal):nth-child(even) td {
    background-color: color-mix(in srgb, var(--hl-low) 55%, transparent);
  }
  .subtotal td {
    font-weight: 600;
    background: color-mix(in srgb, var(--iris) 12%, var(--background));
    border-bottom-color: color-mix(in srgb, var(--iris) 35%, transparent);
  }
  .drillable {
    cursor: pointer;
  }
  .drillable:hover td,
  .drillable:focus-visible td {
    background-color: color-mix(in srgb, var(--hl-med) 45%, transparent);
  }
  .drillable:focus-visible {
    outline-offset: -2px;
  }
  .sticky-label {
    position: sticky;
    left: 0;
    z-index: 1;
    background: var(--background);
  }
  /* The pinned column sits over the scrolled cells, so its stripe and hover
     colors are mixed onto the page background instead of being see-through. */
  tbody tr:not(.subtotal):nth-child(even) td.sticky-label {
    background-color: color-mix(in srgb, var(--hl-low) 55%, var(--background));
  }
  .drillable:hover td.sticky-label,
  .drillable:focus-visible td.sticky-label {
    background-color: color-mix(in srgb, var(--hl-med) 45%, var(--background));
  }
  .sticky-corner {
    left: 0;
    z-index: 20;
  }
</style>
