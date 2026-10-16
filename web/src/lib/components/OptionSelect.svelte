<script lang="ts">
  import * as Select from '$lib/components/ui/select'

  type Option = { value: string; label: string }

  let {
    id,
    label,
    value,
    options,
    anyLabel,
    loading = false,
    disabled = false,
    onChange,
  }: {
    id: string
    label: string
    value: string | undefined
    options: Option[]
    anyLabel: string
    loading?: boolean
    disabled?: boolean
    onChange: (value: string | null) => void
  } = $props()

  const ANY = '__any'
  const selected = $derived(options.find((option) => option.value === value))
</script>

<div class="flex min-w-0 flex-col gap-1.5">
  <label for={id} class="eyebrow">{label}</label>
  <Select.Root
    type="single"
    value={value ?? ANY}
    onValueChange={(next) => onChange(next === ANY ? null : next)}
    disabled={disabled || loading}
  >
    <Select.Trigger {id} class="h-10 w-full rounded-xl bg-hl-low text-sm">
      <span class="truncate" class:text-subtle={!selected}>
        {loading ? 'Loading…' : (selected?.label ?? anyLabel)}
      </span>
    </Select.Trigger>
    <Select.Content class="max-h-72">
      <Select.Item value={ANY} label={anyLabel}>{anyLabel}</Select.Item>
      {#each options as option (option.value)}
        <Select.Item value={option.value} label={option.label}>{option.label}</Select.Item>
      {/each}
    </Select.Content>
  </Select.Root>
</div>
