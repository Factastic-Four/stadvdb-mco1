<script lang="ts">
  import { glow, growBar, reveal } from '$lib/motion/anime'
  import type { ChartLegendSpec } from '$lib/charts/options'

  let {
    legend,
    hoveredKey = $bindable(),
    canSelect,
    onSelect,
  }: {
    legend: ChartLegendSpec
    hoveredKey: string | null
    canSelect: (index: number) => boolean
    onSelect: (index: number) => void
  } = $props()

  const STAGGER_MILLISECONDS = 30
</script>

<div class="flex min-w-0 flex-col gap-3">
  <span class="eyebrow">{legend.title}</span>
  <ul class="flex flex-col gap-0.5">
    {#each legend.items as item, position (item.key)}
      {@const active = hoveredKey === item.key}
      {@const dimmed = hoveredKey !== null && !active}
      {@const selectable = item.index !== undefined && canSelect(item.index)}
      <li use:reveal={{ index: position, step: STAGGER_MILLISECONDS }}>
        <button
          type="button"
          class="legend-row flex w-full flex-col gap-1.5 px-2 py-1.5 text-left transition-all duration-200"
          class:cursor-pointer={selectable}
          class:cursor-default={!selectable}
          class:active
          class:opacity-40={dimmed}
          style:--tone={item.color}
          onmouseenter={() => (hoveredKey = item.key)}
          onmouseleave={() => (hoveredKey = null)}
          onfocus={() => (hoveredKey = item.key)}
          onblur={() => (hoveredKey = null)}
          onclick={() => item.index !== undefined && selectable && onSelect(item.index)}
        >
          <span class="flex items-center justify-between gap-3 text-xs">
            <span class="flex min-w-0 items-center gap-2">
              <span class="swatch size-2.5 shrink-0" aria-hidden="true"></span>
              <span class="truncate" class:font-medium={active}>{item.label}</span>
            </span>
            <span class="numeric shrink-0" class:text-subtle={!active}>{item.display}</span>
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
  .legend-row {
    background: transparent;
    color: var(--text);
  }
  .legend-row.active {
    background: color-mix(in srgb, var(--tone) 12%, transparent);
    color: var(--tone);
    transform: translateX(2px);
  }
  .swatch {
    background: color-mix(in srgb, var(--tone) 70%, transparent);
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--tone) 40%, transparent);
  }
  .active .swatch {
    background: var(--tone);
    box-shadow: 0 0 8px var(--tone);
  }
  .bar {
    background: var(--tone);
    opacity: 0.7;
  }
</style>
