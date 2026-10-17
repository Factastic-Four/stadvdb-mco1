<script lang="ts">
  import { createQuery, useQueryClient } from '@tanstack/svelte-query'
  import type { FilterOption } from '$lib/api/schemas'
  import CheckIcon from '@lucide/svelte/icons/check'
  import CopyIcon from '@lucide/svelte/icons/copy'
  import * as Sheet from '$lib/components/ui/sheet'
  import { Button } from '$lib/components/ui/button'
  import { reportSqlQuery } from '$lib/api/queries'
  import type { QueryParameters } from '$lib/api/client'
  import { FILTER_LABELS } from '$lib/reports/catalog'
  import { VERSION_DESCRIPTIONS, fallbackNote, fellBack, isQueryVersion } from '$lib/reports/versions'
  import { tokenizeSql } from '$lib/reports/sql-highlight'
  import ErrorState from './ErrorState.svelte'
  import LoadingState from './LoadingState.svelte'
  import VersionSelect from './VersionSelect.svelte'

  let {
    open = $bindable(false),
    reportId,
    title,
    parameters,
    serverMilliseconds,
    resultVersion,
    requestedVersion,
  }: {
    open: boolean
    reportId: string
    title: string
    parameters: QueryParameters
    serverMilliseconds: number | null
    resultVersion: string | null
    requestedVersion: string | null
  } = $props()

  const sql = createQuery(() => reportSqlQuery(reportId, parameters, open))
  const tokens = $derived(sql.data ? tokenizeSql(sql.data.sql) : [])
  const fallback = $derived(
    resultVersion !== null && requestedVersion !== null && fellBack(requestedVersion, resultVersion),
  )
  const bound = $derived(Object.entries(sql.data?.parameters ?? {}))

  const queryClient = useQueryClient()

  function valueText(name: string, value: unknown): string {
    if (name !== 'taxi_type') return String(value)
    const options = queryClient.getQueryData<FilterOption[]>(['filters', 'taxi_type'])
    const label = options?.find((option) => String(option.id) === String(value))?.label
    return label ? `${label} (${value})` : String(value)
  }

  let copied = $state(false)

  async function copy() {
    if (!sql.data) return
    await navigator.clipboard.writeText(sql.data.sql)
    copied = true
    setTimeout(() => (copied = false), 1500)
  }
</script>

<Sheet.Root bind:open>
  <Sheet.Content side="right" class="glass flex w-full flex-col gap-0 sm:max-w-2xl">
    <Sheet.Header class="border-b border-border">
      <span class="eyebrow">Query transparency</span>
      <Sheet.Title class="display text-2xl">{title}</Sheet.Title>
      <Sheet.Description class="text-subtle">
        The exact SQL the API runs for the current level, filters and query version. Values are
        sent separately as bound parameters, never pasted into the SQL.
      </Sheet.Description>
    </Sheet.Header>

    <div class="flex flex-1 flex-col gap-5 overflow-y-auto p-4">
      <section class="flex flex-col gap-3">
        <VersionSelect current={requestedVersion} />
        {#if resultVersion}
          <p class="numeric text-xs text-subtle">
            ran <span class="text-text">{resultVersion}</span>
            {#if serverMilliseconds !== null}
              in <span class="text-text">{serverMilliseconds.toLocaleString('en-US')} ms</span> on the server
            {/if}
            {#if isQueryVersion(resultVersion)}
              <span class="text-faint"> · {VERSION_DESCRIPTIONS[resultVersion]}</span>
            {/if}
          </p>
        {/if}
        {#if fallback && resultVersion && requestedVersion}
          <p class="rounded-sm border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-warning" role="note">
            {fallbackNote(requestedVersion, resultVersion)}
          </p>
        {/if}
      </section>

      {#if sql.isPending}
        <LoadingState rows={8} />
      {:else if sql.isError}
        <ErrorState error={sql.error} onRetry={() => sql.refetch()} />
      {:else}
        <section class="flex flex-col gap-2">
          <div class="flex items-center justify-between">
            <h3 class="eyebrow">SQL · level {sql.data.level}</h3>
            <Button variant="ghost" size="sm" onclick={copy}>
              {#if copied}<CheckIcon /> Copied{:else}<CopyIcon /> Copy{/if}
            </Button>
          </div>
          <pre
            class="numeric overflow-x-auto rounded-md bg-base/80 p-4 text-xs leading-relaxed"><code
              >{#each tokens as token, index (index)}<span class={`sql-${token.kind}`}
                  >{token.text}</span
                >{/each}</code
            ></pre>
        </section>

        <section class="flex flex-col gap-2">
          <h3 class="eyebrow">Bound parameters</h3>
          {#if bound.length === 0}
            <p class="text-sm text-subtle">No filters are set, so nothing is bound.</p>
          {:else}
            <table class="w-full text-sm">
              <tbody>
                {#each bound as [name, value] (name)}
                  <tr class="border-b border-border last:border-0">
                    <td class="numeric py-2 pr-4 text-iris">%({name})s</td>
                    <td class="py-2 pr-4 text-subtle">{FILTER_LABELS[name] ?? name}</td>
                    <td class="numeric py-2 text-right">{valueText(name, value)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          {/if}
        </section>
      {/if}
    </div>
  </Sheet.Content>
</Sheet.Root>

<style>
  .sql-keyword {
    color: var(--iris);
  }
  .sql-parameter {
    color: var(--rose);
  }
  .sql-string {
    color: var(--foam);
  }
  .sql-number {
    color: var(--text);
  }
  .sql-comment {
    color: var(--faint);
  }
</style>
