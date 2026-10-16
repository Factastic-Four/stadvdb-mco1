<script lang="ts">
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import CornerLeftUpIcon from '@lucide/svelte/icons/corner-left-up'
  import { Button } from '$lib/components/ui/button'
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import * as Tooltip from '$lib/components/ui/tooltip'
  import { levelLabel, type ReportPresentation } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'

  let {
    presentation,
    levels,
    level,
    defaultLevel,
  }: {
    presentation: ReportPresentation
    levels: string[]
    level: string
    defaultLevel: string
  } = $props()

  function crumbLabel(label: string | null, crumbLevel: string | null): string {
    if (label) return label
    const resolved = crumbLevel ?? defaultLevel
    return `All ${presentation.levels[resolved]?.plural ?? resolved.replaceAll('_', ' ')}`
  }

  const crumbs = $derived(
    view.trail.map((crumb, index) => ({
      index,
      label: crumbLabel(crumb.label, crumb.level),
      level: crumb.level ?? defaultLevel,
    })),
  )
  const here = $derived(crumbLabel(view.label, level))
</script>

<div class="flex flex-wrap items-center justify-between gap-3">
  <nav aria-label="Drill path" class="flex min-w-0 items-center gap-2">
    {#if crumbs.length > 0}
      <Tooltip.Root>
        <Tooltip.Trigger>
          {#snippet child({ props })}
            <Button
              {...props}
              variant="ghost"
              size="icon-sm"
              aria-label="Roll up one level"
              onclick={() => view.rollUpTo(crumbs.length - 1)}
            >
              <CornerLeftUpIcon />
            </Button>
          {/snippet}
        </Tooltip.Trigger>
        <Tooltip.Content>Roll up one level</Tooltip.Content>
      </Tooltip.Root>
    {/if}
    <ol class="flex min-w-0 flex-wrap items-center gap-1 text-sm">
      {#each crumbs as crumb (crumb.index)}
        <li class="flex items-center gap-1">
          <Tooltip.Root>
            <Tooltip.Trigger
              class="rounded-full px-2 py-0.5 text-subtle transition-colors duration-150 hover:bg-hl-med/50 hover:text-text"
              onclick={() => view.rollUpTo(crumb.index)}
            >
              {crumb.label}
            </Tooltip.Trigger>
            <Tooltip.Content>
              Roll up to {levelLabel(presentation, crumb.level).toLowerCase()} level
            </Tooltip.Content>
          </Tooltip.Root>
          <ChevronRightIcon class="size-3.5 text-faint" aria-hidden="true" />
        </li>
      {/each}
      <li aria-current="location" class="truncate px-2 py-0.5 font-medium text-text">{here}</li>
    </ol>
  </nav>

  {#if levels.length > 1}
    <div class="flex items-center gap-2">
      <span class="eyebrow">Level</span>
      <ToggleGroup.Root
        type="single"
        bind:value={() => level, (value) => value && value !== level && view.setLevel(value)}
        variant="outline"
        size="sm"
        class="overflow-hidden rounded-full"
        aria-label="Grouping level"
      >
        {#each levels as option (option)}
          <ToggleGroup.Item value={option} class="font-mono text-xs">
            {levelLabel(presentation, option)}
          </ToggleGroup.Item>
        {/each}
      </ToggleGroup.Root>
    </div>
  {:else}
    <span class="badge-tone" style:--tone="var(--iris)">
      Level: {levelLabel(presentation, level)}
    </span>
  {/if}
</div>
