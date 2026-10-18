<script lang="ts">
  import LoaderCircleIcon from '@lucide/svelte/icons/loader-circle'
  import TriangleAlertIcon from '@lucide/svelte/icons/triangle-alert'
  import ZapIcon from '@lucide/svelte/icons/zap'
  import { glow } from '$lib/motion/anime'
  import { fallbackNote, fellBack } from '$lib/reports/versions'

  let {
    fetching,
    milliseconds,
    serverMilliseconds,
    rows,
    cached,
    version,
    requestedVersion,
  }: {
    fetching: boolean
    milliseconds: number | null
    serverMilliseconds: number | null
    rows: number | null
    cached: boolean
    version: string | null
    requestedVersion: string | null
  } = $props()

  let elapsed = $state(0)

  $effect(() => {
    if (!fetching) return
    const started = performance.now()
    elapsed = 0
    const timer = setInterval(() => {
      elapsed = performance.now() - started
    }, 100)
    return () => clearInterval(timer)
  })

  const seconds = (value: number) => (value > 0 && value < 50 ? '<0.1 s' : `${(value / 1000).toFixed(1)} s`)
  const fallback = $derived(version !== null && requestedVersion !== null && fellBack(requestedVersion, version))
  const rowText = $derived(rows === null ? '' : ` · ${rows.toLocaleString('en-US')} rows`)
</script>

<span
  class="numeric flex items-center gap-1.5 px-2 text-xs whitespace-nowrap text-subtle"
  role="status"
  aria-live="polite"
>
  {#if fetching}
    <LoaderCircleIcon class="size-3.5 animate-spin text-iris" aria-hidden="true" />
    <span class="text-text">{seconds(elapsed)}</span>
    <span class="hidden md:inline">loading</span>
  {:else if milliseconds !== null}
    <span class="flex" use:glow><ZapIcon class="size-3.5 text-iris" aria-hidden="true" /></span>
    {#if serverMilliseconds !== null}
      <span>db <span class="text-text">{seconds(serverMilliseconds)}</span></span>
      <span class="text-faint" aria-hidden="true">·</span>
    {/if}
    <span>total <span class="text-text">{seconds(milliseconds)}</span></span>
    {#if version && fallback}
      <span class="text-faint" aria-hidden="true">·</span>
      <span class="badge-tone" style:--tone={fallback ? 'var(--gold)' : 'var(--foam)'} title={fallback && requestedVersion ? fallbackNote(requestedVersion, version) : undefined}>
        {#if fallback}<TriangleAlertIcon class="size-3" aria-hidden="true" />{requestedVersion} → {version}{:else}{version}{/if}
      </span>
    {/if}
    <span class="hidden sm:inline">{cached ? ' · cached' : ''}{rowText}</span>
  {/if}
</span>
