import type { ReservedSeat } from '../types'

export const money = (paise: number) =>
  new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: paise % 100 ? 2 : 0,
  }).format(paise / 100)
export const dateTime = (date: string) =>
  new Date(date).toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
export const shortDate = (date: string) =>
  new Date(date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
export const seatNames = (seats: ReservedSeat[]) =>
  seats.map((s) => `${s.row_label}${s.number}`).join(', ')
export const message = (error: unknown) =>
  error instanceof Error ? error.message : 'Please try again.'
export function safeNext(value: string | null) {
  return value?.startsWith('/') && !value.startsWith('//') ? value : '/'
}
