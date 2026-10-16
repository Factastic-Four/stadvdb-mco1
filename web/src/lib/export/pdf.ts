import { jsPDF } from 'jspdf'
import { autoTable } from 'jspdf-autotable'

export type PdfReport = {
  title: string
  question: string
  operation: string
  details: string[]
  chart: { png: Blob; width: number; height: number } | null
  headers: string[]
  rows: string[][]
  numericColumns: number[]
  subtotalRows: number[]
}

const PAGE_MARGIN_MILLIMETERS = 14
const INK = '#2a2737'
const MUTED = '#6e6a86'
const RULE = '#dcd8e4'
const ACCENT = '#907aa9'

async function dataUrl(blob: Blob): Promise<string> {
  return await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

// A print-friendly copy of the current view: light page, the chart as shown,
// and every row of the table.
export async function buildPdf(report: PdfReport): Promise<Blob> {
  const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' })
  const pageWidth = pdf.internal.pageSize.getWidth()
  const contentWidth = pageWidth - PAGE_MARGIN_MILLIMETERS * 2
  let cursor = PAGE_MARGIN_MILLIMETERS + 2

  pdf.setTextColor(ACCENT)
  pdf.setFont('courier', 'normal')
  pdf.setFontSize(8)
  pdf.text(report.operation.toUpperCase(), PAGE_MARGIN_MILLIMETERS, cursor)
  cursor += 8

  pdf.setTextColor(INK)
  pdf.setFont('times', 'normal')
  pdf.setFontSize(22)
  pdf.text(report.title, PAGE_MARGIN_MILLIMETERS, cursor)
  cursor += 6

  pdf.setFont('helvetica', 'normal')
  pdf.setFontSize(10)
  pdf.setTextColor(MUTED)
  pdf.text(report.question, PAGE_MARGIN_MILLIMETERS, cursor)
  cursor += 6

  pdf.setFont('courier', 'normal')
  pdf.setFontSize(8)
  for (const line of report.details) {
    pdf.text(line, PAGE_MARGIN_MILLIMETERS, cursor)
    cursor += 4
  }
  cursor += 2

  if (report.chart) {
    const ratio = report.chart.height / report.chart.width
    const chartWidth = contentWidth
    const chartHeight = Math.min(chartWidth * ratio, 110)
    const fittedWidth = chartHeight / ratio
    pdf.addImage(
      await dataUrl(report.chart.png),
      'PNG',
      PAGE_MARGIN_MILLIMETERS,
      cursor,
      fittedWidth,
      chartHeight,
      undefined,
      'FAST',
    )
    cursor += chartHeight + 6
  }

  autoTable(pdf, {
    head: [report.headers],
    body: report.rows,
    startY: cursor,
    margin: { left: PAGE_MARGIN_MILLIMETERS, right: PAGE_MARGIN_MILLIMETERS },
    styles: { font: 'helvetica', fontSize: 8, textColor: INK, lineColor: RULE, cellPadding: 1.8 },
    headStyles: { fillColor: '#f2e9e1', textColor: MUTED, fontStyle: 'normal', font: 'courier' },
    alternateRowStyles: { fillColor: '#fbf8f4' },
    columnStyles: Object.fromEntries(report.numericColumns.map((index) => [index, { halign: 'right' }])),
    didParseCell: (hook) => {
      if (hook.section === 'head' && report.numericColumns.includes(hook.column.index)) {
        hook.cell.styles.halign = 'right'
      }
      if (hook.section === 'body' && report.subtotalRows.includes(hook.row.index)) {
        hook.cell.styles.fontStyle = 'bold'
        hook.cell.styles.fillColor = '#efe8f5'
      }
    },
    didDrawPage: () => {
      const pageHeight = pdf.internal.pageSize.getHeight()
      pdf.setFont('courier', 'normal')
      pdf.setFontSize(7)
      pdf.setTextColor(MUTED)
      pdf.text(
        `NYC Taxi OLAP · page ${pdf.getCurrentPageInfo().pageNumber}`,
        PAGE_MARGIN_MILLIMETERS,
        pageHeight - 6,
      )
    },
  })

  return pdf.output('blob')
}
