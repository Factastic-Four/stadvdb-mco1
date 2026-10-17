<script lang="ts">
  import { glow, growBar, reveal } from '$lib/motion/anime'
  import type { RankedZone } from '$lib/charts/zone-map'

  let {
    title,
    items,
    selected,
    hoveredId = $bindable(),
    onSelect,
  }: {
    title: string
    items: RankedZone[]
    selected: string | undefined
    hoveredId: string | null
    onSelect: (id: string) => void
  } = $props()

  const STAGGER_MILLISECONDS = 30
</script>

<div class="flex min-w-0 flex-col gap-3">
  <span class="eyebrow">{title}</span>
  <ul class="flex flex-col gap-0.5">
    {#each items as item, position (item.id)}
      {@const active = hoveredId === item.id}
      {@const dimmed = hoveredId !== null && !active}
      <li use:reveal={{ index: position, step: STAGGER_MILLISECONDS }}>
        <button
          type="button"
          class="row flex w-full cursor-pointer flex-col gap-1.5 rounded-sm px-2 py-1.5 text-left transition-all duration-200"
          class:active
          class:selected={item.id === selected}
          class:opacity-40={dimmed}
          onmouseenter={() => (hoveredId = item.id)}
          onmouseleave={() => (hoveredId = null)}
          onfocus={() => (hoveredId = item.id)}
          onblur={() => (hoveredId = null)}
          onclick={() => onSelect(item.id)}
          aria-pressed={item.id === selected}
        >
          <span class="flex items-baseline justify-between gap-3 text-xs">
            <span class="flex min-w-0 flex-col">
              <span class="truncate" class:font-medium={active || item.id === selected}>{item.zone}</span>
              <span class="truncate text-[0.65rem] text-subtle">{item.borough}</span>
            </span>
            <span class="numeric shrink-0">{item.display}</span>
          </span>
          <span class="block h-px w-full bg-border/50" aria-hidden="true">
            <span class="bar block h-px origin-left" use:growBar={Math.max(item.share, 0.02)} use:glow></span>
          </span>
        </button>
      </li>
    {/each}
  </ul>
</div>

<style>
  .row {
    background: transparent;
    color: var(--text);
  }
  .row.active,
  .row.selected {
    background: color-mix(in srgb, var(--iris) 12%, transparent);
    color: var(--iris);
  }
  .row.active {
    transform: translateX(2px);
  }
  .bar {
    background: var(--iris);
    opacity: 0.7;
  }
</style>
