<script lang="ts">
  import type { Component, Snippet } from 'svelte'

  let {
    icon: Icon,
    tone = 'var(--subtle)',
    title,
    role,
    children,
    action,
  }: {
    icon: Component
    tone?: string
    title: string
    role?: 'alert' | 'status'
    children: Snippet
    action?: Snippet
  } = $props()
</script>

<div class="flex justify-center px-2 py-8">
  <div
    {role}
    class="glass fade-in-up flex w-full max-w-md flex-col items-center gap-4 rounded-2xl px-8 py-10 text-center"
  >
    <div
      class="mb-1 flex size-12 items-center justify-center rounded-full border border-hl-med bg-surface"
      style:color={tone}
    >
      <Icon class="size-5" aria-hidden="true" />
    </div>
    <div class="flex flex-col gap-1.5">
      <h3 class="text-lg font-medium text-text">{title}</h3>
      <div class="voice">{@render children()}</div>
    </div>
    {#if action}
      <div class="mt-1">{@render action()}</div>
    {/if}
  </div>
</div>
