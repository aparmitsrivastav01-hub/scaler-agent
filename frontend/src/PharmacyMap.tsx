import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { formatDistance, type Pharmacy, type UserLocation } from './pharmacyTypes'

type Props = {
  location: UserLocation
  pharmacies: Pharmacy[]
  selectedId?: string
  onSelect: (pharmacy: Pharmacy) => void
}

export default function PharmacyMap({ location, pharmacies, selectedId, onSelect }: Props) {
  const elementRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<L.Map | null>(null)
  const layerRef = useRef<L.LayerGroup | null>(null)

  useEffect(() => {
    if (!elementRef.current || mapRef.current) return
    const map = L.map(elementRef.current, { scrollWheelZoom: false, zoomControl: true })
      .setView([location.latitude, location.longitude], 14)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map)
    mapRef.current = map
    layerRef.current = L.layerGroup().addTo(map)
    const resize = window.setTimeout(() => map.invalidateSize(), 80)
    return () => {
      window.clearTimeout(resize)
      map.remove()
      mapRef.current = null
      layerRef.current = null
    }
  }, [location.latitude, location.longitude])

  useEffect(() => {
    const map = mapRef.current
    const layer = layerRef.current
    if (!map || !layer) return
    layer.clearLayers()
    const bounds = L.latLngBounds([[location.latitude, location.longitude]])

    L.circleMarker([location.latitude, location.longitude], {
      radius: 9,
      color: '#fff',
      weight: 3,
      fillColor: '#1677f9',
      fillOpacity: 1,
    }).bindPopup('Your shared location').addTo(layer)

    pharmacies.forEach((pharmacy, index) => {
      const isGeneric = pharmacy.category !== 'PRIVATE'
      const marker = L.marker([pharmacy.latitude, pharmacy.longitude], {
        icon: L.divIcon({
          className: `pharmacy-map-marker ${isGeneric ? 'generic' : 'private'} ${selectedId === pharmacy.pharmacy_id ? 'selected' : ''}`,
          html: `<span><i>${index + 1}</i></span>`,
          iconSize: [30, 36],
          iconAnchor: [15, 32],
        }),
      })
      const popup = document.createElement('div')
      const title = document.createElement('strong')
      title.textContent = pharmacy.name
      const detail = document.createElement('p')
      detail.textContent = `${pharmacy.category_label} · ${formatDistance(pharmacy.distance_meters)}`
      popup.append(title, detail)
      marker.bindPopup(popup).on('click', () => onSelect(pharmacy)).addTo(layer)
      bounds.extend([pharmacy.latitude, pharmacy.longitude])
    })

    map.fitBounds(bounds, { padding: [24, 24], maxZoom: 15 })
    window.setTimeout(() => map.invalidateSize(), 30)
  }, [location, pharmacies, selectedId, onSelect])

  return <div ref={elementRef} className="pharmacy-map" role="application" aria-label="Map showing your location and nearby pharmacies" />
}

