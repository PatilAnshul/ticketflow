import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, request, setCsrf } from './api'
import { money, safeNext, seatNames } from './format'

afterEach(() => {
  vi.unstubAllGlobals()
  setCsrf('')
})
describe('API boundary', () => {
  it('includes cookies and the session CSRF token on a mutation', async () => {
    const fetch = vi.fn().mockResolvedValue(new Response('{"id":"hold"}', { status: 201 }))
    vi.stubGlobal('fetch', fetch)
    setCsrf('session-csrf')
    await request('/holds', { method: 'POST', body: '{}' })
    expect(fetch).toHaveBeenCalledWith(
      '/api/holds',
      expect.objectContaining({
        credentials: 'include',
        headers: expect.objectContaining({
          'X-CSRF-Token': 'session-csrf',
          'Content-Type': 'application/json',
        }),
      }),
    )
  })
  it('preserves a useful conflict response for the seat-selection screen', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(new Response('{"error":{"message":"Seat taken"}}', { status: 409 })),
    )
    await expect(request('/holds')).rejects.toEqual(new ApiError(409, 'Seat taken'))
  })
  it('handles logout with no response body', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    expect(await request('/auth/logout', { method: 'POST' })).toBeUndefined()
  })
})
describe('display and navigation', () => {
  it('keeps redirects inside the app', () => {
    expect(safeNext('//other.example')).toBe('/')
    expect(safeNext('https://other.example')).toBe('/')
    expect(safeNext('/shows/example/seats')).toBe('/shows/example/seats')
  })
  it('renders paise without rounding away a fractional rupee', () => {
    expect(money(10050)).toContain('100.50')
    expect(money(0)).toContain('0')
  })
  it('keeps seat labels unambiguous', () => {
    expect(
      seatNames([{ id: '1', row_label: 'AB', number: 12, section: 'Standard', price: 100 }]),
    ).toBe('AB12')
  })
})
