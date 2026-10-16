<div class="flex min-h-0 flex-1 flex-col overflow-hidden" role="status" aria-live="polite">
  <span class="sr-only">Loading results</span>
  <div class="flex flex-none flex-col border-b border-border/50 md:flex-row md:h-[45dvh] md:min-h-[22rem]">
    <div class="flex shrink-0 gap-3 border-b border-border/50 p-4 md:w-64 md:flex-col md:border-r md:border-b-0">
      {#each [0, 1] as card (card)}
        <div class="shimmer h-24 flex-1 rounded-lg bg-hl-low md:flex-none"></div>
      {/each}
    </div>
    <div class="relative flex min-h-64 min-w-0 flex-1 flex-col items-center justify-center gap-3 p-4">
      <div class="shimmer absolute inset-4 rounded-lg bg-hl-low/60"></div>
    </div>
  </div>
  <div class="flex flex-1 flex-col gap-2 p-4">
    {#each [0, 1, 2, 3] as row (row)}
      <div class="shimmer h-9 rounded-sm bg-hl-low"></div>
    {/each}
  </div>
</div>
