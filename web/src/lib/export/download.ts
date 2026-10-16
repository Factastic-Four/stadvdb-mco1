export function downloadBlob(blob: Blob, fileName: string) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = fileName
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function exportFileName(
  reportId: string,
  level: string,
  extension: string,
  tag?: string,
): string {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  const stamp = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`
  const taxi = tag ? `-${tag.toLowerCase().replaceAll(/[^a-z0-9]+/g, '-')}` : ''
  return `nyc-taxi-${reportId}-${level}${taxi}-${stamp}.${extension}`
}
