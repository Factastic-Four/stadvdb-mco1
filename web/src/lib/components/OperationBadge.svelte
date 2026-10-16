<script lang="ts">
  import { operationTone } from '$lib/reports/catalog'

  let { operation }: { operation: string } = $props()
</script>

<span class="badge-tone" style:--tone={operationTone(operation)}>{operation}</span>
