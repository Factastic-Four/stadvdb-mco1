export type ChartTheme = {
  text: string
  subtle: string
  faint: string
  surface: string
  overlay: string
  gridLine: string
  border: string
  series: string[]
  heat: [string, string]
  fontBody: string
  fontCode: string
}

function token(styles: CSSStyleDeclaration, name: string): string {
  return styles.getPropertyValue(`--${name}`).trim()
}

// Read after the theme attribute changes, so charts follow the current theme.
export function readChartTheme(source: Element = document.documentElement): ChartTheme {
  const styles = getComputedStyle(source)
  const read = (name: string) => token(styles, name)
  return {
    text: read('text'),
    subtle: read('subtle'),
    faint: read('faint'),
    surface: read('surface'),
    overlay: read('overlay'),
    gridLine: read('hl-med'),
    border: read('hl-high'),
    series: ['iris', 'foam', 'rose', 'gold', 'pine', 'love', 'subtle', 'faint'].map(read),
    heat: [read('hl-low'), read('iris')],
    // ECharts writes fonts into SVG attributes as-is; double quotes there break
    // the exported SVG, so the family names use single quotes.
    fontBody: read('font-body').replaceAll('"', "'"),
    fontCode: read('font-code').replaceAll('"', "'"),
  }
}
