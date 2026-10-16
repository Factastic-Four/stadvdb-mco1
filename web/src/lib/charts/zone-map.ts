import type { ReportResponse } from '$lib/api/schemas'
import { formatCell, type ColumnFormat } from '$lib/reports/catalog'
import { echarts, type ChartOption } from './echarts'
import { tooltip } from './options'
import type { ChartTheme } from './theme'

const MAP_NAME = 'nyc'
const GEOJSON_URL = '/taxi_zones.geojson'
const AREA_ASPECT = 0.76
const CITY_WIDTH = 0.56
const CITY_HEIGHT = 0.42
export const MAX_ZOOM = 14
const RANKING_ROWS = 10

export type MapMetric = { key: string; label: string; format: ColumnFormat }

export const MAP_METRICS: Record<string, MapMetric[]> = {
  drilldown: [
    { key: 'trips', label: 'Trips', format: 'count' },
    { key: 'tip_pct', label: 'Tip rate', format: 'percent' },
  ],
  pivot: [{ key: 'total', label: 'Trips', format: 'count' }],
}

export const MAP_LEVEL = 'zone'

export const hasMap = (reportId: string): boolean => reportId in MAP_METRICS

export type ZoneShape = {
  zone: string
  borough: string
  bbox: [number, number, number, number]
}

export type ZoneStat = { label: string; value: string }

export type MapSide = {
  title: string
  ranking: RankedZone[]
  detail: { zone: string; borough: string; stats: ZoneStat[] } | null
}

export type RankedZone = {
  id: string
  zone: string
  borough: string
  value: number
  display: string
  share: number
}

export type ZoneMap = {
  zones: Map<string, ZoneShape>
}

type Feature = {
  geometry: { coordinates: unknown }
  properties: { LocationID: number | string; zone: string; borough: string }
}

type FeatureCollection = { type: 'FeatureCollection'; features: Feature[] }

function isFeatureCollection(value: unknown): value is FeatureCollection {
  if (typeof value !== 'object' || value === null) return false
  const features = (value as { features?: unknown }).features
  return (
    Array.isArray(features) &&
    features.every(
      (feature) =>
        typeof feature === 'object' &&
        feature !== null &&
        typeof (feature as Feature).properties?.zone === 'string',
    )
  )
}

function boundsOf(coordinates: unknown): [number, number, number, number] {
  const box: [number, number, number, number] = [Infinity, Infinity, -Infinity, -Infinity]
  const walk = (node: unknown) => {
    if (!Array.isArray(node)) return
    if (typeof node[0] === 'number' && typeof node[1] === 'number') {
      box[0] = Math.min(box[0], node[0])
      box[1] = Math.min(box[1], node[1])
      box[2] = Math.max(box[2], node[0])
      box[3] = Math.max(box[3], node[1])
      return
    }
    node.forEach(walk)
  }
  walk(coordinates)
  return box
}

export function focusFor(box: [number, number, number, number]): { center: [number, number]; zoom: number } {
  const width = Math.max(box[2] - box[0], 0.001)
  const height = Math.max(box[3] - box[1], 0.001)
  const zoom = 0.4 * Math.min(CITY_WIDTH / width, CITY_HEIGHT / height)
  return {
    center: [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2],
    zoom: Math.min(MAX_ZOOM, Math.max(2, zoom)),
  }
}

let loading: Promise<ZoneMap> | null = null

export function loadZoneMap(): Promise<ZoneMap> {
  loading ??= fetch(GEOJSON_URL)
    .then((response) => {
      if (!response.ok) throw new Error('The zone map could not be loaded.')
      return response.json() as Promise<unknown>
    })
    .then((geojson) => {
      if (!isFeatureCollection(geojson)) throw new Error('The zone map file is not valid GeoJSON.')
      const zones = new Map<string, ZoneShape>()
      for (const feature of geojson.features) {
        const id = String(feature.properties.LocationID)
        feature.properties.LocationID = id
        zones.set(id, {
          zone: feature.properties.zone,
          borough: feature.properties.borough,
          bbox: boundsOf(feature.geometry.coordinates),
        })
      }
      echarts.registerMap(MAP_NAME, geojson as unknown as Parameters<typeof echarts.registerMap>[1])
      return { zones }
    })
    .catch((error: unknown) => {
      loading = null
      throw error
    })
  return loading
}

export type MapSummary = {
  mapped: number
  hiddenRows: number
  hiddenValue: number
}

export type MapArguments = {
  data: ReportResponse
  metric: MapMetric
  zoneMap: ZoneMap
  selected: string | undefined
  theme: ChartTheme
  scaleMax?: number
}

export function buildMapOption({ data, metric, zoneMap, selected, theme, scaleMax }: MapArguments): {
  option: ChartOption
  summary: MapSummary
  ranking: RankedZone[]
} {
  const keyColumn = data.columns.indexOf('location_key')
  const valueColumn = data.columns.indexOf(metric.key)
  const values = new Map<string, number>()
  const summary: MapSummary = { mapped: 0, hiddenRows: 0, hiddenValue: 0 }

  for (const row of data.rows) {
    const value = row[valueColumn]
    if (typeof value !== 'number') continue
    const id = String(row[keyColumn])
    if (!zoneMap.zones.has(id)) {
      summary.hiddenRows += 1
      summary.hiddenValue += value
    } else {
      values.set(id, value)
      summary.mapped += 1
    }
  }

  const squash = metric.format === 'count'
  const scale = (value: number) => (squash ? Math.sqrt(value) : value)
  const maximum = scale(scaleMax ?? Math.max(1, ...values.values()))
  const peak = Math.max(1, ...values.values())
  const ranking = [...values]
    .sort((first, second) => second[1] - first[1])
    .slice(0, RANKING_ROWS)
    .map(([id, value]) => ({
      id,
      zone: zoneMap.zones.get(id)?.zone ?? id,
      borough: zoneMap.zones.get(id)?.borough ?? '',
      value,
      display: formatCell(value, metric.format),
      share: value / peak,
    }))
  const selectedStyle = { itemStyle: { borderColor: theme.text, borderWidth: 2 } }
  const items: { name: string; value?: number; itemStyle?: object }[] = [...values].map(
    ([name, value]) => ({ name, value: scale(value), ...(name === selected ? selectedStyle : {}) }),
  )
  if (selected && !values.has(selected) && zoneMap.zones.has(selected)) {
    items.push({ name: selected, ...selectedStyle })
  }

  const describe = (id: string): string => {
    const shape = zoneMap.zones.get(id)
    const header = shape ? `${shape.zone}<br/><span style="opacity:.7">${shape.borough}</span>` : id
    const value = values.get(id)
    if (value !== undefined) {
      return `${header}<br/><b>${formatCell(value, metric.format)}</b> ${metric.label.toLowerCase()}`
    }
    return `${header}<br/>no trips in this selection`
  }

  return {
    summary,
    ranking,
    option: {
      animationDuration: 400,
      textStyle: { fontFamily: theme.fontBody, color: theme.text },
      tooltip: tooltip(theme, {
        trigger: 'item',
        formatter: (params: { name: string }) => describe(params.name),
      }),
      visualMap: {
        min: 0,
        max: maximum,
        orient: 'vertical',
        left: 8,
        bottom: 8,
        itemWidth: 10,
        itemHeight: 110,
        calculable: false,
        text: ['high', 'low'],
        formatter: (value: number) => formatCell(squash ? Math.round(value * value) : value, metric.format),
        textStyle: { color: theme.subtle, fontFamily: theme.fontCode, fontSize: 10 },
        inRange: { color: theme.heat },
      },
      series: [
        {
          name: metric.label,
          type: 'map',
          map: MAP_NAME,
          nameProperty: 'LocationID',
          roam: true,
          scaleLimit: { min: 1, max: 14 },
          aspectScale: AREA_ASPECT,
          selectedMode: false,
          left: 8,
          right: 8,
          top: 8,
          bottom: 8,
          label: { show: false },
          itemStyle: { areaColor: theme.surface, borderColor: theme.border, borderWidth: 0.6 },
          emphasis: {
            focus: 'self',
            label: { show: false },
            itemStyle: {
              areaColor: theme.series[0],
              borderColor: theme.text,
              borderWidth: 1.5,
              shadowBlur: 14,
              shadowColor: theme.series[0],
            },
          },
          blur: { itemStyle: { opacity: 0.3 } },
          data: items,
        },
      ],
    },
  }
}
