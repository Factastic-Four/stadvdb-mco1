import type { ReportResponse } from '$lib/api/schemas'
import { echarts } from './echarts'
import { chartFor } from './options'
import { readChartTheme } from './theme'

// Draws the chart off screen in a given theme, for exports that should not
// depend on the theme shown in the app (the PDF is always on a light page).
export function renderChartSvg(
  data: ReportResponse,
  themeId: string,
  width: number,
  height: number,
): { svg: string; background: string } | null {
  const probe = document.createElement('div')
  probe.dataset.theme = themeId
  probe.hidden = true
  document.body.append(probe)
  try {
    const theme = readChartTheme(probe)
    const spec = chartFor(data, theme)
    if (!spec) return null
    const chart = echarts.init(null, null, { renderer: 'svg', ssr: true, width, height })
    chart.setOption({ ...spec.option, animation: false })
    const svg = chart.renderToSVGString()
    chart.dispose()
    return { svg, background: theme.surface }
  } finally {
    probe.remove()
  }
}
