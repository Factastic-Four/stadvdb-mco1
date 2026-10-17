export const QUERY_VERSIONS = ['original', 'rewrite', 'index', 'mv'] as const

export type QueryVersion = (typeof QUERY_VERSIONS)[number]

export const VERSION_DESCRIPTIONS: Record<QueryVersion, string> = {
  original: 'Joins every trip to its dimensions, then aggregates.',
  rewrite: 'Aggregates the fact table first, then joins the small result.',
  index: 'The rewrite, helped by the covering indexes.',
  mv: 'Reads the pre-aggregated summary tables.',
}

export const isQueryVersion = (value: string): value is QueryVersion =>
  (QUERY_VERSIONS as readonly string[]).includes(value)

export const fellBack = (requested: string, used: string): boolean => requested !== used

export const fallbackNote = (requested: string, used: string): string =>
  `${requested} could not serve this request (no summary table covers it, or it is missing), so the ${used} SQL ran instead.`
