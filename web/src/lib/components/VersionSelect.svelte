<script lang="ts">
  import * as ToggleGroup from '$lib/components/ui/toggle-group'
  import { QUERY_VERSIONS, VERSION_DESCRIPTIONS, isQueryVersion } from '$lib/reports/versions'
  import { queryVersion } from '$lib/state/version.svelte'

  let { current }: { current: string | null } = $props()

  const shown = $derived(queryVersion.selected ?? current ?? '')
</script>

<div class="flex max-w-full items-center gap-2">
  <span class="eyebrow">Query version</span>
  <ToggleGroup.Root
    type="single"
    bind:value={() => shown, (value) => value && isQueryVersion(value) && queryVersion.select(value)}
    variant="outline"
    size="sm"
    class="overflow-hidden rounded-sm"
    aria-label="Query version"
  >
    {#each QUERY_VERSIONS as version (version)}
      <ToggleGroup.Item value={version} class="font-mono text-xs" title={VERSION_DESCRIPTIONS[version]}>
        {version}
      </ToggleGroup.Item>
    {/each}
  </ToggleGroup.Root>
</div>
