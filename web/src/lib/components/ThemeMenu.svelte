<script lang="ts">
  import ChevronDownIcon from '@lucide/svelte/icons/chevron-down'
  import PaletteIcon from '@lucide/svelte/icons/palette'
  import RotateCcwIcon from '@lucide/svelte/icons/rotate-ccw'
  import * as Popover from '$lib/components/ui/popover'
  import { THEMES, theme, type ThemePreference } from '$lib/state/theme.svelte'

  const choices: { id: ThemePreference; label: string }[] = [
    { id: 'system', label: 'Match system' },
    ...THEMES.map((item) => ({ id: item.id, label: item.label })),
  ]
</script>

<Popover.Root>
  <Popover.Trigger
    class="eyebrow flex h-8 items-center gap-1.5 rounded-full border border-border px-3 text-text transition-colors duration-150 hover:bg-hl-med/50 data-[state=open]:bg-hl-med/50"
    aria-label="Change theme"
  >
    <PaletteIcon class="size-3.5" aria-hidden="true" />
    <span class="hidden sm:inline">Theme</span>
    <ChevronDownIcon class="size-3.5" aria-hidden="true" />
  </Popover.Trigger>
  <Popover.Content align="end" class="w-80 rounded-2xl p-0">
    <div class="border-b border-border px-4 py-3">
      <p class="eyebrow">Customize</p>
    </div>
    <div class="flex flex-col gap-3 p-4">
      <div class="flex items-center justify-between">
        <p class="eyebrow">Presets</p>
        <button
          type="button"
          class="eyebrow flex items-center gap-1 transition-colors duration-150 hover:text-text"
          onclick={() => theme.choose('system')}
        >
          <RotateCcwIcon class="size-3" aria-hidden="true" />
          Reset
        </button>
      </div>
      <div class="flex flex-wrap gap-2" role="radiogroup" aria-label="Theme presets">
        {#each choices as choice (choice.id)}
          <button
            type="button"
            role="radio"
            aria-checked={theme.preference === choice.id}
            class="rounded-full border border-border px-3 py-1.5 font-mono text-[0.7rem] text-subtle transition-colors duration-150 hover:bg-hl-med/50 hover:text-text aria-checked:border-iris/50 aria-checked:bg-iris/12 aria-checked:text-iris"
            onclick={() => theme.choose(choice.id)}
          >
            {choice.label}
          </button>
        {/each}
      </div>
    </div>
  </Popover.Content>
</Popover.Root>
