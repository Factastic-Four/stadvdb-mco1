<script lang="ts">
  import type { Snippet } from 'svelte'
  import MenuIcon from '@lucide/svelte/icons/menu'
  import { Button } from '$lib/components/ui/button'
  import * as Sheet from '$lib/components/ui/sheet'
  import ThemeMenu from './ThemeMenu.svelte'

  let { nav, children }: { nav: Snippet<[() => void]>; children: Snippet } = $props()

  let drawerOpen = $state(false)
  const closeDrawer = () => (drawerOpen = false)
</script>

<div class="aurora-bg" aria-hidden="true"></div>

<div class="flex min-h-screen flex-col">
  <header class="glass sticky top-0 z-10 rounded-none border-x-0 border-t-0">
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
        <span class="font-medium tracking-tight">NYC Taxi OLAP</span>
        <span class="eyebrow hidden truncate sm:inline">2025 trip warehouse</span>
      </div>
      <ThemeMenu />
    </div>
  </header>

  <div class="mx-auto flex w-full max-w-[1440px] flex-1 gap-6 px-4 py-6 sm:px-6 lg:py-8">
    <aside class="hidden w-64 shrink-0 lg:block">
      <div class="sticky top-22">
        {@render nav(() => {})}
      </div>
    </aside>
    <main class="flex min-w-0 flex-1 flex-col gap-6">
      {@render children()}
    </main>
  </div>
</div>

<Sheet.Root bind:open={drawerOpen}>
  <Sheet.Content side="left" class="glass w-72 p-4">
    <Sheet.Header class="p-0 pb-2">
      <Sheet.Title class="font-medium">NYC Taxi OLAP</Sheet.Title>
      <Sheet.Description class="sr-only">Choose a report</Sheet.Description>
    </Sheet.Header>
    {@render nav(closeDrawer)}
  </Sheet.Content>
</Sheet.Root>
