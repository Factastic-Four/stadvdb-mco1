<script lang="ts">
  import { onMount } from 'svelte'
  import { dance } from '$lib/motion/anime'

  let { rows = 6 }: { rows?: number } = $props()

  const SHOW_AFTER_MILLISECONDS = 200
  let started = Date.now()
  let visible = $state(false)
  let seconds = $state(0)

  onMount(() => {
    started = Date.now()
    const timer = setInterval(() => {
      const elapsed = Date.now() - started
      visible = elapsed >= SHOW_AFTER_MILLISECONDS
      seconds = Math.floor(elapsed / 1000)
    }, 100)
    return () => clearInterval(timer)
  })
</script>

<div class="flex flex-col gap-4" role="status" aria-live="polite" aria-busy="true">
  {#if visible}
    <p class="voice flex items-center gap-2">
      <span class="flex gap-1" aria-hidden="true">
        {#each [0, 1, 2] as dot (dot)}
          <span class="size-1.5 rounded-full bg-iris" use:dance></span>
        {/each}
      </span>
      Running query{seconds >= 1 ? ` · ${seconds} s` : '…'}
      {#if seconds >= 5}
        <span class="text-faint"> · large queries on the full data can take a while</span>
      {/if}
    </p>
    <div class="flex flex-col gap-2">
      {#each Array.from({ length: rows }, (_, index) => index) as index (index)}
        <div
          class="shimmer h-9 rounded-sm bg-hl-low"
          style:opacity={1 - index * (0.6 / rows)}
        ></div>
      {/each}
    </div>
  {:else}
    <span class="sr-only">Loading</span>
  {/if}
</div>
