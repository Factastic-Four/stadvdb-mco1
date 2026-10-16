<script lang="ts">
  import type { ReportInfo } from '$lib/api/schemas'
  import { presentationFor } from '$lib/reports/catalog'
  import OperationBadge from './OperationBadge.svelte'

  let {
    reports,
    current,
    onSelect,
  }: { reports: ReportInfo[]; current: string | null; onSelect: (id: string) => void } = $props()
</script>

<nav aria-label="Reports" class="flex flex-col gap-1">
  <p class="eyebrow px-3 pb-2">Reports</p>
  {#each reports as report (report.id)}
    {@const presentation = presentationFor(report.id, report.title)}
    <button
      type="button"
      class="group flex w-full flex-col items-start gap-1.5 rounded-2xl px-3.5 py-2.5 text-left transition-colors duration-150 hover:bg-hl-med/50 disabled:cursor-not-allowed disabled:opacity-50 aria-[current=page]:bg-iris/12"
      aria-current={report.id === current ? 'page' : undefined}
      disabled={!report.available}
      onclick={() => onSelect(report.id)}
    >
      <span
        class="text-sm font-medium text-text group-aria-[current=page]:text-iris"
      >
        {presentation.title}
      </span>
      <OperationBadge operation={report.operation} />
    </button>
  {/each}
</nav>
