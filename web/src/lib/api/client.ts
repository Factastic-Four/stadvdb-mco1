import type { z } from 'zod'
import { errorBodySchema } from './schemas'

export class ApiError extends Error {
  status: number

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
  }
}

export type QueryParameters = Record<string, string | number | null | undefined>

export function toSearch(parameters: QueryParameters): string {
  const search = new URLSearchParams()
  for (const [name, value] of Object.entries(parameters)) {
    if (value === null || value === undefined || value === '') continue
    search.set(name, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ''
}

export async function getJson<Schema extends z.ZodType>(
  path: string,
  schema: Schema,
  parameters: QueryParameters = {},
  signal?: AbortSignal,
): Promise<z.infer<Schema>> {
  let response: Response
  try {
    response = await fetch(`/api${path}${toSearch(parameters)}`, { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'The API is not reachable. Is the backend running?')
  }
  const body: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const parsed = errorBodySchema.safeParse(body)
    throw new ApiError(response.status, parsed.success ? parsed.data.detail : response.statusText)
  }
  const parsed = schema.safeParse(body)
  if (!parsed.success) {
    throw new ApiError(response.status, 'The API sent a response in an unexpected shape.')
  }
  return parsed.data
}
