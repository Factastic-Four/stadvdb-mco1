import { z } from 'zod'
import { timing, timingKey } from '$lib/state/timing.svelte'
import { getJson, type QueryParameters } from './client'
import {
  filterOptionSchema,
  reportInfoSchema,
  reportResponseSchema,
  sqlResponseSchema,
  zoneOptionSchema,
} from './schemas'

const OPTIONS_STALE_MILLISECONDS = 30 * 60 * 1000

export const FILTER_LISTS = {
  borough: 'boroughs',
  vendor: 'vendors',
  payment_type: 'payment-types',
  rate_code: 'rate-codes',
  taxi_type: 'taxi-types',
} as const

export type ListFilter = keyof typeof FILTER_LISTS

export function reportListQuery() {
  return {
    queryKey: ['reports'],
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      getJson('/reports', z.array(reportInfoSchema), {}, signal),
    staleTime: OPTIONS_STALE_MILLISECONDS,
  }
}

export function filterOptionsQuery(filter: ListFilter) {
  return {
    queryKey: ['filters', filter],
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      getJson(`/filters/${FILTER_LISTS[filter]}`, z.array(filterOptionSchema), {}, signal),
    staleTime: OPTIONS_STALE_MILLISECONDS,
  }
}

export function zoneOptionsQuery(borough: string | undefined) {
  return {
    queryKey: ['filters', 'zones', borough ?? null],
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      getJson('/filters/zones', z.array(zoneOptionSchema), { borough }, signal),
    staleTime: OPTIONS_STALE_MILLISECONDS,
  }
}

export function reportQuery(reportId: string, parameters: QueryParameters) {
  return {
    queryKey: ['report', reportId, parameters],
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const started = performance.now()
      const response = await getJson(`/reports/${reportId}`, reportResponseSchema, parameters, signal)
      timing.record(timingKey(reportId, parameters), performance.now() - started)
      return response
    },
    retry: false,
  }
}

export function reportSqlQuery(reportId: string, parameters: QueryParameters, enabled: boolean) {
  return {
    queryKey: ['report-sql', reportId, parameters],
    queryFn: ({ signal }: { signal: AbortSignal }) =>
      getJson(`/reports/${reportId}/sql`, sqlResponseSchema, parameters, signal),
    enabled,
    retry: false,
  }
}
