import type { ReportResponse } from '$lib/api/schemas'
import { formatCell, type ColumnFormat } from '$lib/reports/catalog'
import { echarts, type ChartOption } from './echarts'
import { tooltip } from './options'
import type { ChartTheme } from './theme'

export type MapLevel = 'zone' | 'borough'

type MapSource = { mapName: string; url: string; nameProperty: string; keyColumn: string }

const MAP_SOURCES: Record<MapLevel, MapSource> = {
  zone: { mapName: 'nyc', url: '/taxi_zones.geojson', nameProperty: 'LocationID', keyColumn: 'location_key' },
  borough: { mapName: 'nyc-boroughs', url: '/borough.geojson', nameProperty: 'borough', keyColumn: 'label' },
}
const AREA_ASPECT = 0.76
const CITY_WIDTH = 0.56
const CITY_HEIGHT = 0.42
const ZONE_FIT = 0.4
const BOROUGH_FIT = 0.9
const BOROUGH_MIN_ZOOM = 1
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
export const BOROUGH_MAP_LEVEL = 'borough'

export const isMapLevel = (level: string): level is MapLevel => level in MAP_SOURCES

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
  properties: { LocationID?: number | string; zone?: string; borough: string }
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
        typeof (feature as Feature).properties?.borough === 'string',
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

type Focus = { center: [number, number]; zoom: number }

export function focusFor(box: [number, number, number, number], fit = ZONE_FIT, floor = 2): Focus {
  const width = Math.max(box[2] - box[0], 0.001)
  const height = Math.max(box[3] - box[1], 0.001)
  const zoom = fit * Math.min(CITY_WIDTH / width, CITY_HEIGHT / height)
  return {
    center: [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2],
    zoom: Math.min(MAX_ZOOM, Math.max(floor, zoom)),
  }
}

export function boroughFocus(zoneMap: ZoneMap, borough: string): Focus | undefined {
  const box = boroughBounds(zoneMap, borough)
  return box ? focusFor(box, BOROUGH_FIT, BOROUGH_MIN_ZOOM) : undefined
}

function boroughBounds(zoneMap: ZoneMap, borough: string): [number, number, number, number] | null {
  const boxes = [...zoneMap.zones.values()].filter((shape) => shape.borough === borough).map((shape) => shape.bbox)
  if (boxes.length === 0) return null
  return [
    Math.min(...boxes.map((box) => box[0])),
    Math.min(...boxes.map((box) => box[1])),
    Math.max(...boxes.map((box) => box[2])),
    Math.max(...boxes.map((box) => box[3])),
  ]
}

const loading: Partial<Record<MapLevel, Promise<ZoneMap>>> = {}

export function loadZoneMap(level: MapLevel = 'zone'): Promise<ZoneMap> {
  const source = MAP_SOURCES[level]
  loading[level] ??= fetch(source.url)
    .then((response) => {
      if (!response.ok) throw new Error('The map could not be loaded.')
      return response.json() as Promise<unknown>
    })
    .then((geojson) => {
      if (!isFeatureCollection(geojson)) throw new Error('The map file is not valid GeoJSON.')
      const zones = new Map<string, ZoneShape>()
      for (const feature of geojson.features) {
        const { borough } = feature.properties
        const id = level === 'zone' ? String(feature.properties.LocationID) : borough
        if (level === 'zone') feature.properties.LocationID = id
        zones.set(id, {
          zone: feature.properties.zone ?? borough,
          borough,
          bbox: boundsOf(feature.geometry.coordinates),
        })
      }
      echarts.registerMap(source.mapName, geojson as unknown as Parameters<typeof echarts.registerMap>[1])
      return { zones }
    })
    .catch((error: unknown) => {
      delete loading[level]
      throw error
    })
  return loading[level]
}

export type MapSummary = {
  mapped: number
  hiddenRows: number
  hiddenValue: number
}

export type MapArguments = {
  level: MapLevel
  data: ReportResponse
  metric: MapMetric
  zoneMap: ZoneMap
  selected: string | undefined
  theme: ChartTheme
  scaleMax?: number
  focus?: Focus
}

export function buildMapOption({ level, data, metric, zoneMap, selected, theme, scaleMax, focus }: MapArguments): {
  option: ChartOption
  summary: MapSummary
  ranking: RankedZone[]
} {
  const source = MAP_SOURCES[level]
  const keyColumn = data.columns.indexOf(source.keyColumn)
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

  const boroughOf = (id: string) => {
    const shape = zoneMap.zones.get(id)
    return shape && shape.zone !== shape.borough ? shape.borough : ''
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
      borough: boroughOf(id),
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
    const header = shape
      ? shape.zone === shape.borough
        ? shape.zone
        : `${shape.zone}<br/><span style="opacity:.7">${shape.borough}</span>`
      : id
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
          map: source.mapName,
          nameProperty: source.nameProperty,
          roam: true,
          scaleLimit: { min: 1, max: 14 },
          aspectScale: AREA_ASPECT,
          selectedMode: false,
          ...focus,
          left: 8,
          right: 8,
          top: 8,
          bottom: 8,
          label: { show: false },
          itemStyle: { areaColor: theme.surface, borderColor: theme.border, borderWidth: level === 'zone' ? 0.6 : 1 },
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
