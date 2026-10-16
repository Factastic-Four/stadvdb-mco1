<script lang="ts">
  import SearchXIcon from '@lucide/svelte/icons/search-x'
  import { Button } from '$lib/components/ui/button'
  import StateCard from './StateCard.svelte'

  let {
    title = 'No trips match',
    message = 'nothing was recorded for these filters. try a wider date range or fewer filters.',
    actionLabel = 'Reset filters',
    onAction,
  }: { title?: string; message?: string; actionLabel?: string; onAction?: () => void } = $props()
</script>

<StateCard icon={SearchXIcon} {title} role="status">
  <p>{message}</p>
  {#snippet action()}
    {#if onAction}
      <Button size="sm" onclick={onAction}>{actionLabel}</Button>
    {/if}
  {/snippet}
</StateCard>
