import { expect, test } from 'vitest'
import type { FeedItem } from './api'
import { nextFlights } from './sieve'

const item = (n: number): FeedItem => ({ n, title: `Job ${n}`, company: '', verdict: 'pay', why: '' })

test('each post flies once', () => {
  const first = nextFlights([item(1), item(2)], 0)
  expect(first.flights.map((f) => f.key)).toEqual([1, 2])
  expect(nextFlights([item(1), item(2)], first.last).flights).toEqual([])
  expect(nextFlights([item(2), item(3)], first.last).flights.map((f) => f.key)).toEqual([3])
})

test('a burst shows only the latest few, and none of them comes back later', () => {
  const burst = Array.from({ length: 40 }, (_, i) => item(i + 1))
  const next = nextFlights(burst, 0)
  expect(next.flights).toHaveLength(6)
  expect(next.last).toBe(40)
})
