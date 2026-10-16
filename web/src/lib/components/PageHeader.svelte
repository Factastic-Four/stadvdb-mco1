<script lang="ts">
  let { eyebrow, title, subhead }: { eyebrow: string; title: string; subhead: string } = $props()
</script>

<header class="fade-in-up flex flex-col gap-2">
  <span class="eyebrow">{eyebrow}</span>
  <h1 class="display text-4xl sm:text-5xl"><span class="gradient-text">{title}</span></h1>
  {#if subhead}
    <p class="voice max-w-2xl">{subhead}</p>
  {/if}
</header>
