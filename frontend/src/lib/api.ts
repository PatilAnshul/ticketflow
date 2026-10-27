import type {
  CancellationReceipt,
  EventRemoval,
  NotificationPage,
  GeneratedEvent,
  GeneratorInput,
  GeneratorSettings,
  Account,
  Analytics,
  Booking,
  Event,
  EventInput,
  Hold,
  Page,
  Payment,
  Seat,
  SeatRow,
  Show,
  ShowInput,
  Venue,
} from '../types'

let csrfToken = ''
export function setCsrf(token: string) {
  csrfToken = token
}
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}
export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
      ...init.headers,
    },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(
      response.status,
      body?.error?.message || 'Something went wrong. Please try again.',
    )
  }
  return response.status === 204 ? (undefined as T) : response.json()
}
const json = (method: string, body?: unknown): RequestInit => ({
  method,
  ...(body === undefined ? {} : { body: JSON.stringify(body) }),
})
export const api = {
  me: () => request<Account>('/auth/me'),
  login: (email: string, password: string) =>
    request<Account>('/auth/login', json('POST', { email, password })),
  register: (name: string, email: string, password: string) =>
    request<Account>('/auth/register', json('POST', { name, email, password })),
  logout: () => request<void>('/auth/logout', json('POST')),
  profile: (name: string) => request<Account>('/auth/me', json('PATCH', { name })),
  events: (params = new URLSearchParams()) => request<Page<Event>>(`/events?${params}`),
  event: (id: string) => request<Event>(`/events/${id}`),
  venues: () => request<Venue[]>('/venues'),
  shows: (id: string) => request<Show[]>(`/events/${id}/shows`),
  show: (id: string) => request<Show>(`/shows/${id}`),
  seats: (id: string) => request<Seat[]>(`/shows/${id}/seats`),
  reserve: (show_id: string, seat_ids: string[]) =>
    request<Hold>('/holds', json('POST', { show_id, seat_ids })),
  hold: (id: string) => request<Hold>(`/holds/${id}`),
  confirm: (id: string, key: string, outcome: 'success' | 'failed') =>
    request<Payment>(`/holds/${id}/confirm`, {
      ...json('POST', { outcome }),
      headers: { 'Idempotency-Key': key },
    }),
  bookings: (page = 1, period = 'all') =>
    request<Page<Booking>>(`/bookings?page=${page}&period=${period}`),
  booking: (id: string) => request<Booking>(`/bookings/${id}`),
  cancel: (id: string) => request<CancellationReceipt>(`/bookings/${id}/cancel`, json('POST')),
  deleteEvent: (id: string) => request<EventRemoval>(`/events/${id}`, json('DELETE')),
  notifications: (page = 1, size = 20, unreadOnly = false) =>
    request<NotificationPage>(
      `/notifications?page=${page}&page_size=${size}${unreadOnly ? '&unread_only=true' : ''}`,
    ),
  readNotification: (id: string) => request<void>(`/notifications/${id}/read`, json('PATCH')),
  readAllNotifications: () => request<void>('/notifications/read-all', json('POST')),
  analytics: () => request<Analytics>('/admin/analytics'),
  adminEvents: () => request<Page<Event>>('/admin/events'),
  adminShows: () => request<Show[]>('/admin/shows'),
  generator: () => request<GeneratorSettings>('/admin/generator'),
  saveGenerator: (data: GeneratorInput) =>
    request<GeneratorSettings>('/admin/generator', json('PUT', data)),
  generateEvent: () => request<GeneratedEvent>('/admin/generator/generate', json('POST')),
  adminBookings: (page = 1) => request<Page<Booking>>(`/admin/bookings?page=${page}`),
  saveEvent: (data: EventInput, id?: string) =>
    request<Event>(id ? `/events/${id}` : '/events', json(id ? 'PUT' : 'POST', data)),
  createVenue: (data: Omit<Venue, 'id'> & { rows: SeatRow[] }) =>
    request<Venue>('/venues', json('POST', data)),
  updateVenue: (id: string, data: Omit<Venue, 'id'>) =>
    request<Venue>(`/venues/${id}`, json('PUT', data)),
  layout: (id: string, rows: SeatRow[]) =>
    request<Venue>(`/venues/${id}/layout`, json('PUT', { rows })),
  saveShow: (data: ShowInput, id?: string) =>
    request<Show>(id ? `/shows/${id}` : '/shows', json(id ? 'PUT' : 'POST', data)),
  cancelShow: (id: string) => request<void>(`/shows/${id}/cancel`, json('POST')),
}
