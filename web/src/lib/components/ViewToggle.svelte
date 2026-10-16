<script lang="ts">
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import { view, type Display } from '$lib/state/view.svelte'
</script>

<div class="flex items-center">
  <ToggleGroup.Root
    type="single"
    bind:value={() => view.display, (value) => value && view.setDisplay(value as Display)}
    variant="outline"
    size="sm"
    class="overflow-hidden rounded-sm"
    aria-label="Chart or map"
  >
    <ToggleGroup.Item value="data" class="font-mono text-xs">Chart</ToggleGroup.Item>
    <ToggleGroup.Item value="map" class="font-mono text-xs">Map</ToggleGroup.Item>
  </ToggleGroup.Root>
</div>
