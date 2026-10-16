<script lang="ts">
  import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query'
  import { Toaster } from '$lib/components/ui/sonner'
  import * as Tooltip from '$lib/components/ui/tooltip'
  import App from './App.svelte'

  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { refetchOnWindowFocus: false, staleTime: 5 * 60 * 1000 },
    },
  })
</script>

<QueryClientProvider client={queryClient}>
  <Tooltip.Provider delayDuration={300}>
    <App />
  </Tooltip.Provider>
  <Toaster position="bottom-right" />
</QueryClientProvider>
