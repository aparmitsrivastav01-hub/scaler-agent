export type LocationSource = 'browser' | 'manual'

export type UserLocation = {
  latitude: number
  longitude: number
  source: LocationSource
  formatted_address?: string
}

export type Pharmacy = {
  pharmacy_id: string
  name: string
  category: 'JAN_AUSHADHI' | 'GENERIC' | 'PRIVATE' | string
  category_label: string
  address: string | null
  latitude: number
  longitude: number
  distance_meters: number | null
  phone: string | null
  phone_source: string | null
  website: string | null
  opening_hours: string | null
  source: string
  provider_categories: string[]
  directions_url: string
}

export type OrderDraft = {
  medicine_name: string
  strength?: string
  dosage_form?: string
  quantity?: string
  preferred_category: 'GENERIC' | 'PRIVATE'
}

export function formatDistance(distanceMeters: number | null): string {
  if (distanceMeters === null || !Number.isFinite(distanceMeters)) return 'Distance unavailable'
  return distanceMeters < 1000 ? `about ${Math.round(distanceMeters)} m` : `about ${(distanceMeters / 1000).toFixed(1)} km`
}
