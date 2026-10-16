<script lang="ts">
  import CircleAlertIcon from '@lucide/svelte/icons/circle-alert'
  import ClockAlertIcon from '@lucide/svelte/icons/clock-alert'
  import DatabaseZapIcon from '@lucide/svelte/icons/database-zap'
  import FunnelXIcon from '@lucide/svelte/icons/funnel-x'
  import WifiOffIcon from '@lucide/svelte/icons/wifi-off'
  import { Button } from '$lib/components/ui/button'
  import { ApiError } from '$lib/api/client'
  import { FILTER_LABELS } from '$lib/reports/catalog'
  import StateCard from './StateCard.svelte'

  let {
    error,
    onRetry,
    onReset,
  }: { error: Error; onRetry?: () => void; onReset?: () => void } = $props()

  // The API names filters by their parameter (date_from); show the labels people see.
  const message = $derived(
    Object.entries(FILTER_LABELS).reduce(
      (text, [name, label]) => text.replaceAll(name, `"${label.toLowerCase()}"`),
      error.message,
    ),
  )

  const status = $derived(error instanceof ApiError ? error.status : -1)
  const copy = $derived.by(() => {
    switch (status) {
      case 0:
        return {
          icon: WifiOffIcon,
          title: 'Cannot reach the API',
          hint: 'start the backend with uvicorn, then retry.',
        }
      case 400:
        return { icon: FunnelXIcon, title: 'These filters are not valid', hint: 'change or reset the filters.' }
      case 504:
        return {
          icon: ClockAlertIcon,
          title: 'The query took too long',
          hint: 'try a narrower date range or pick a borough, then retry.',
        }
      case 503:
        return {
          icon: DatabaseZapIcon,
          title: 'The database is not available',
          hint: 'check that docker is running and the warehouse is loaded, then retry.',
        }
      default:
        return { icon: CircleAlertIcon, title: 'Something went wrong', hint: 'retry, or reload the page.' }
    }
  })
</script>

<StateCard icon={copy.icon} tone="var(--love)" title={copy.title} role="alert">
  <p class="text-text">{message}</p>
  <p>{copy.hint}</p>
  {#snippet action()}
    {#if status === 400 && onReset}
      <Button size="sm" onclick={onReset}>Reset filters</Button>
    {:else if onRetry && status !== 400}
      <Button variant="outline" size="sm" onclick={onRetry}>Retry</Button>
    {/if}
  {/snippet}
</StateCard>
