<script lang="ts">
  import { untrack, type Component } from 'svelte'
  import { bob, breathe, reveal, sheen, spotlight, tilt, tween } from '$lib/motion/anime'

  let {
    label,
    value,
    format,
    icon,
    tone,
    index,
    note,
  }: {
    label: string
    value: number
    format: (value: number) => string
    icon: Component
    tone: string
    index: number
    note?: string
  } = $props()

  const Icon = $derived(icon)
  let shown = $state(0)

  $effect(() => {
    const target = value
    return tween(untrack(() => shown), target, (next) => (shown = next))
  })
</script>

<div
  class="metric glass spotlight rounded-lg group relative flex min-w-40 grow flex-col gap-1.5 overflow-hidden p-3 xl:gap-2 sm:w-52 sm:grow-0 xl:w-full xl:p-4"
  style:--tone={tone}
  use:reveal={{ index, step: 60 }}
  use:spotlight
  use:tilt
>
  <div class="wash" aria-hidden="true" use:breathe></div>
  <div class="sheen-track" aria-hidden="true"><div class="sheen-band" use:sheen></div></div>
  <div class="relative flex items-center justify-between gap-2">
    <span class="eyebrow">{label}</span>
    <span class="chip-icon flex size-6 items-center justify-center" use:bob>
      <Icon class="size-3" aria-hidden="true" />
    </span>
  </div>
  <span class="display numeric-display relative text-2xl leading-none xl:text-3xl text-text">
    {format(shown)}
  </span>
  <div class="relative hidden items-center justify-between gap-2 xl:flex">
    <span class="rule h-0.5 w-12 origin-left transition-all duration-200 group-hover:w-20"></span>
    {#if note}
      <span class="voice">{note}</span>
    {/if}
  </div>
</div>

<style>
  .numeric-display {
    font-variant-numeric: tabular-nums;
  }
  .wash {
    position: absolute;
    inset: 0;
    background: color-mix(in srgb, var(--tone) 10%, transparent);
    mask-image: radial-gradient(ellipse at 100% 0%, black 0%, transparent 60%);
    pointer-events: none;
  }
  .chip-icon {
    background: color-mix(in srgb, var(--tone) 10%, transparent);
    border: 1px solid color-mix(in srgb, var(--tone) 20%, transparent);
    color: var(--tone);
  }
  .rule {
    background: var(--tone);
    opacity: 0.55;
  }
  .metric:hover .rule {
    opacity: 0.9;
    box-shadow: 0 0 8px var(--tone);
  }
</style>
