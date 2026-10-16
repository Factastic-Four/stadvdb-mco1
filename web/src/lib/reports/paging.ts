import type { RowRecord } from './drill'

export type PageSize = 25 | 50 | 'all'

// With subtotals, a group is a run of detail rows plus the subtotal rows after it,
// so paging never separates a subtotal from what it adds up. Without subtotals,
// every row is its own group.
export function groupRows(
  rows: RowRecord[],
  isDetail: (row: RowRecord) => boolean,
  hasSubtotals: boolean,
): RowRecord[][] {
  if (!hasSubtotals) return rows.map((row) => [row])
  const groups: RowRecord[][] = []
  for (const row of rows) {
    const last = groups.at(-1)
    if (!last || (isDetail(row) && !isDetail(last[last.length - 1]))) groups.push([row])
    else last.push(row)
  }
  return groups
}

// Each page holds whole groups, filling up to `size` detail rows.
export function paginate(
  groups: RowRecord[][],
  size: PageSize,
  isDetail: (row: RowRecord) => boolean,
): RowRecord[][][] {
  if (size === 'all') return [groups]
  const pages: RowRecord[][][] = []
  let page: RowRecord[][] = []
  let details = 0
  for (const group of groups) {
    const groupDetails = group.filter(isDetail).length
    if (page.length > 0 && details + groupDetails > size) {
      pages.push(page)
      page = []
      details = 0
    }
    page.push(group)
    details += groupDetails
  }
  if (page.length > 0) pages.push(page)
  return pages.length > 0 ? pages : [[]]
}

export function matchesSearch(row: RowRecord, columns: string[], query: string): boolean {
  const needle = query.trim().toLowerCase()
  if (!needle) return true
  return columns.some((column) => String(row[column] ?? '').toLowerCase().includes(needle))
}
