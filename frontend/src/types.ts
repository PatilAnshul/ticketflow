export interface Account {
  id: string
  name: string
  email: string
  role: 'customer' | 'admin'
  csrf_token: string
}
export type Category = 'Music' | 'Cinema' | 'Comedy' | 'Theatre' | 'Sports'
export const categories: Category[] = ['Music', 'Cinema', 'Comedy', 'Theatre', 'Sports']
export interface Event {
  id: string
  title: string
  description: string
  category: Category
  duration_minutes: number
  image_url: string
  published: boolean
  next_show: string | null
  min_price: number | null
}
export interface EventInput {
  title: string
  description: string
  category: Category
  duration_minutes: number
  image_url: string
  published: boolean
}
export interface Venue {
  id: string
  name: string
  city: string
  address: string
}
export interface SeatRow {
  label: string
  count: number
  section: string
}
export interface Show {
  id: string
  event_id: string
  venue_id: string
  starts_at: string
  status: string
  event_title: string
  venue_name: string
  city: string
  min_price: number
  total_seats: number
  available_seats: number
}
export interface ShowInput {
  event_id: string
  venue_id: string
  starts_at: string
  base_price: number
  section_prices: Record<string, number>
}
export interface ReservedSeat {
  id: string
  row_label: string
  number: number
  section: string
  price: number
}
export interface Seat extends ReservedSeat {
  status: 'available' | 'held' | 'booked'
}
export interface Hold {
  id: string
  show_id: string
  status: 'active' | 'expired' | 'confirmed'
  expires_at: string
  server_now: string
  total_amount: number
  seats: ReservedSeat[]
}
export interface Payment {
  id: string
  outcome: 'success' | 'failed'
  booking_id: string | null
  amount: number
  replayed: boolean
}
export interface Booking {
  id: string
  reference: string
  show_id: string
  status: 'confirmed' | 'cancelled'
  total_amount: number
  refund_amount: number
  created_at: string
  cancelled_at: string | null
  event_title: string
  venue_name: string
  city: string
  starts_at: string
  can_cancel: boolean
  seats: ReservedSeat[]
}
export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
export interface Occupancy {
  show_id: string
  event_title: string
  venue_name: string
  starts_at: string
  total: number
  booked: number
  held: number
  available: number
}
export interface Analytics {
  total_events: number
  total_shows: number
  tickets_booked: number
  gross_revenue: number
  refunds: number
  net_revenue: number
  occupancy: Occupancy[]
}
