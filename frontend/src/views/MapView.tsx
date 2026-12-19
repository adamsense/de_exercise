import { CircleMarker, MapContainer, TileLayer, Tooltip as LTooltip, useMap } from 'react-leaflet'
import { useEffect } from 'react'
import type { RankRow } from '../types'

function Fit({ rows }: { rows: RankRow[] }) {
  const map = useMap()
  useEffect(() => {
    const pts = rows.filter((r) => r.lat != null).map((r) => [r.lat, r.lon] as [number, number])
    if (pts.length) map.fitBounds(pts, { padding: [40, 40], maxZoom: 8 })
  }, [rows, map])
  return null
}

/** Leaflet on free OpenStreetMap tiles: no API key. Attribution is required by OSM. */
export function MapView({ rows, selected, onPick }: { rows: RankRow[]; selected: string | null; onPick: (c: string) => void }) {
  return (
    <>
      <div className="mapw">
        <MapContainer center={[39.5, -98.35]} zoom={4} scrollWheelZoom>
          <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <Fit rows={rows} />
          {[...rows].reverse().map((r) => (
            <CircleMarker key={r.iata} center={[r.lat, r.lon]} radius={6 + (r.score ?? 0) / 7}
              pathOptions={{ color: '#2f6fdb', weight: selected === r.iata ? 3 : 1.5, fillOpacity: 0.15 + ((r.score ?? 0) / 100) * 0.75 }}
              eventHandlers={{ click: () => onPick(r.iata) }}>
              <LTooltip permanent direction="right" offset={[8, 0]}>{r.iata} {r.score?.toFixed(0)}</LTooltip>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
      <p className="note" style={{ marginTop: 8 }}>Circle size and shade show the score with the current weights. Switch to Table for the breakdown.</p>
    </>
  )
}
