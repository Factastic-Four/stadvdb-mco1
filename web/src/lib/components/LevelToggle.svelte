<script lang="ts">
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import { levelLabel, type ReportPresentation } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'

  let {
    presentation,
    levels,
    level,
  }: { presentation: ReportPresentation; levels: string[]; level: string } = $props()
</script>

{#if levels.length > 1}
  <div class="flex max-w-full items-center gap-2 overflow-x-auto">
    <span class="eyebrow">By</span>
    <ToggleGroup.Root
      type="single"
      bind:value={() => level, (value) => value && value !== level && view.setLevel(value)}
      variant="outline"
      size="sm"
      class="overflow-hidden rounded-sm"
      aria-label="Grouping level"
    >
      {#each levels as option (option)}
        <ToggleGroup.Item value={option} class="font-mono text-xs">
          {levelLabel(presentation, option)}
        </ToggleGroup.Item>
      {/each}
    </ToggleGroup.Root>
  </div>
{/if}
