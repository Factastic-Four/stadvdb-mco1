<script lang="ts">
  import XIcon from '@lucide/svelte/icons/x'
  import { reveal } from '$lib/motion/anime'
  import { Button } from '$lib/components/ui/button'
  import type { ZoneStat } from '$lib/charts/zone-map'

  let {
    zone,
    borough,
    stats,
    onClear,
  }: { zone: string; borough: string; stats: ZoneStat[]; onClear: () => void } = $props()
</script>

<div class="detail flex flex-col gap-3 rounded-lg border p-4" use:reveal>
  <div class="flex items-start justify-between gap-2">
    <div class="flex min-w-0 flex-col gap-1">
      <span class="eyebrow">Selected zone</span>
      <span class="display truncate text-2xl leading-tight text-text">{zone}</span>
      <span class="text-xs text-subtle">{borough}</span>
    </div>
    <Button variant="ghost" size="icon-sm" aria-label="Clear zone filter" onclick={onClear}>
      <XIcon />
    </Button>
  </div>
  {#if stats.length > 0}
    <dl class="grid grid-cols-2 gap-x-4 gap-y-3">
      {#each stats as stat (stat.label)}
        <div class="flex flex-col gap-1">
          <dt class="eyebrow">{stat.label}</dt>
          <dd class="numeric text-sm text-text">{stat.value}</dd>
        </div>
      {/each}
    </dl>
  {:else}
    <p class="voice">no trips in this selection.</p>
  {/if}
</div>

<style>
  .detail {
    border-color: color-mix(in srgb, var(--iris) 35%, transparent);
    background: color-mix(in srgb, var(--iris) 6%, transparent);
  }
</style>
