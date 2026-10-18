<script lang="ts">
  import type { Snippet } from 'svelte'
  import MenuIcon from '@lucide/svelte/icons/menu'
  import { Button } from '$lib/components/ui/button'
  import * as Sheet from '$lib/components/ui/sheet'
  import { cursorGlow, particles, shift } from '$lib/motion/anime'
  import ThemeMenu from './ThemeMenu.svelte'

  let { nav, children }: { nav: Snippet<[() => void]>; children: Snippet } = $props()

  let drawerOpen = $state(false)
  const closeDrawer = () => (drawerOpen = false)
</script>

<div class="aurora-bg" aria-hidden="true" use:particles>
  <div class="cursor-glow" use:cursorGlow></div>
</div>

<div class="flex min-h-dvh flex-col pb-[env(safe-area-inset-bottom)] workspace:h-dvh workspace:overflow-hidden">
  <header class="glass sticky top-0 z-20 shrink-0 rounded-none border-x-0 border-t-0 pt-[env(safe-area-inset-top)]">
    <div class="mx-auto flex h-14 max-w-[1440px] items-center gap-3 px-4 sm:px-6">
      <Button
        variant="ghost"
        size="icon"
        class="lg:hidden"
        aria-label="Open report list"
        onclick={() => (drawerOpen = true)}
      >
        <MenuIcon />
      </Button>
      <div class="flex min-w-0 flex-1 items-baseline gap-3">
        <span class="gradient-text font-medium tracking-tight" use:shift>NYC Taxi OLAP</span>
        <span class="eyebrow hidden truncate sm:inline">2025 trip warehouse</span>
      </div>
      <ThemeMenu />
    </div>
  </header>

  <div class="flex min-h-0 w-full flex-1 workspace:overflow-hidden">
    <aside class="hidden w-64 shrink-0 overflow-y-auto border-r border-border/50 p-4 lg:block">
      {@render nav(() => {})}
    </aside>
    <main class="flex min-h-0 min-w-0 flex-1 flex-col">
      {@render children()}
    </main>
  </div>
</div>

<Sheet.Root bind:open={drawerOpen}>
  <Sheet.Content side="left" class="glass w-72 overflow-y-auto p-4">
    <Sheet.Header class="p-0 pb-2">
      <Sheet.Title class="font-medium">NYC Taxi OLAP</Sheet.Title>
      <Sheet.Description class="sr-only">Choose a report</Sheet.Description>
    </Sheet.Header>
    {@render nav(closeDrawer)}
  </Sheet.Content>
</Sheet.Root>
