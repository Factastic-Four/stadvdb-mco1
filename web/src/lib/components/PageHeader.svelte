<script lang="ts">
  import type { Snippet } from 'svelte'
  import ChevronRightIcon from '@lucide/svelte/icons/chevron-right'
  import { levelLabel, type ReportPresentation } from '$lib/reports/catalog'
  import { view } from '$lib/state/view.svelte'
  import OperationBadge from './OperationBadge.svelte'

  let {
    operation,
    presentation,
    level,
    defaultLevel,
    children,
  }: {
    operation: string
    presentation: ReportPresentation
    level: string
    defaultLevel: string
    children?: Snippet
  } = $props()

  function crumbLabel(label: string | null, crumbLevel: string | null): string {
    if (label) return label
    const resolved = crumbLevel ?? defaultLevel
    return `All ${presentation.levels[resolved]?.plural ?? resolved.replaceAll('_', ' ')}`
  }

  const crumbs = $derived(
    view.trail.slice(1).map((crumb, offset) => ({
      index: offset + 1,
      label: crumbLabel(crumb.label, crumb.level),
      level: crumb.level ?? defaultLevel,
    })),
  )
  const here = $derived(crumbLabel(view.label, level))
  const atRoot = $derived(view.trail.length === 0)
</script>

<header
  class="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border/50 bg-background/80 px-4 backdrop-blur"
>
  <nav aria-label="Drill path" class="flex min-w-0 items-center gap-1.5 text-sm">
    {#if atRoot}
      <h1 class="truncate font-medium text-text" title={presentation.question}>{presentation.title}</h1>
    {:else}
      <button
        type="button"
        class="truncate rounded-sm px-1 py-0.5 font-medium text-subtle transition-colors duration-150 hover:bg-hl-med/50 hover:text-text"
        title={presentation.question}
        onclick={() => view.rollUpTo(0)}
      >
        {presentation.title}
      </button>
      {#each crumbs as crumb (crumb.index)}
        <ChevronRightIcon class="size-3.5 shrink-0 text-faint" aria-hidden="true" />
        <button
          type="button"
          class="truncate rounded-sm px-1 py-0.5 text-subtle transition-colors duration-150 hover:bg-hl-med/50 hover:text-text"
          title={`Roll up to ${levelLabel(presentation, crumb.level).toLowerCase()} level`}
          onclick={() => view.rollUpTo(crumb.index)}
        >
          {crumb.label}
        </button>
      {/each}
      <ChevronRightIcon class="size-3.5 shrink-0 text-faint" aria-hidden="true" />
      <span aria-current="location" class="truncate px-1 py-0.5 font-medium text-text">{here}</span>
    {/if}
    <span class="hidden shrink-0 pl-2 md:inline"><OperationBadge {operation} /></span>
  </nav>

  <div class="flex shrink-0 items-center gap-1">
    {@render children?.()}
  </div>
</header>
