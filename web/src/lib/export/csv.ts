function escapeCsv(value: string): string {
  return /[",\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value
}

export function toCsv(headers: string[], rows: string[][], summary?: string): Blob {
  const lines = [headers, ...rows].map((line) => line.map(escapeCsv).join(','))
  if (summary) lines.unshift(`# ${summary}`)
  return new Blob([`${lines.join('\r\n')}\r\n`], { type: 'text/csv;charset=utf-8' })
}
