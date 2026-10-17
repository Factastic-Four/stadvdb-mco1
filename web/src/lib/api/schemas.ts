import { z } from 'zod'

export const reportInfoSchema = z.object({
  id: z.string(),
  title: z.string(),
  operation: z.string(),
  levels: z.array(z.string()),
  default_level: z.string(),
  filters: z.array(z.string()),
  available: z.boolean(),
})

export const cellSchema = z.union([z.string(), z.number(), z.null()])

export const reportResponseSchema = z.object({
  report: z.string(),
  level: z.string(),
  next_level: z.string().nullable(),
  columns: z.array(z.string()),
  rows: z.array(z.array(cellSchema)),
  totals: z.record(z.string(), cellSchema),
  query_ms: z.number(),
  version: z.string(),
  requested_version: z.string(),
})

export const filterOptionSchema = z.object({
  id: z.union([z.number(), z.string()]),
  label: z.string(),
})

export const zoneOptionSchema = z.object({
  id: z.number(),
  label: z.string(),
  borough: z.string().nullable(),
})

export const sqlResponseSchema = z.object({
  report: z.string(),
  level: z.string(),
  version: z.string(),
  requested_version: z.string(),
  sql: z.string(),
  parameters: z.record(z.string(), z.union([z.string(), z.number(), z.null()])),
})

export const errorBodySchema = z.object({ detail: z.string() })

export type ReportInfo = z.infer<typeof reportInfoSchema>
export type Cell = z.infer<typeof cellSchema>
export type ReportResponse = z.infer<typeof reportResponseSchema>
export type FilterOption = z.infer<typeof filterOptionSchema>
export type ZoneOption = z.infer<typeof zoneOptionSchema>
export type SqlResponse = z.infer<typeof sqlResponseSchema>
