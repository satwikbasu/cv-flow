import { expect, test } from 'vitest'
import { clock, initials, listText, nextDaily, plural, scaleTop, skillText, yearsText } from './words'

test('lists and counts read like a sentence', () => {
  expect(listText(['Pune'])).toBe('Pune')
  expect(listText(['Pune', 'Kochi', 'Remote'])).toBe('Pune, Kochi and Remote')
  expect(plural(1, 'post')).toBe('1 post')
  expect(plural(0, 'post')).toBe('0 posts')
})

test('years, time and names', () => {
  expect([0, 1, 4, 15].map(yearsText)).toEqual(['Fresher', '1 year', '4 years', '15+ years'])
  expect(clock(72)).toBe('1:12')
  expect(initials('Asha Menon Pillai')).toBe('AM')
  expect(initials('')).toBe('')
})

test('the pay scale has room for every job and for the hope', () => {
  expect(scaleTop(12)).toBe(20)
  expect(scaleTop(0)).toBe(15)
  expect(scaleTop(12, [16, null, 34])).toBe(40)
})

test('the next daily search is today only while its time is ahead', () => {
  expect(nextDaily('08:30', new Date(2026, 2, 4, 7, 0))).toBe('today, 08:30')
  expect(nextDaily('08:30', new Date(2026, 2, 4, 9, 0))).toBe('tomorrow, 08:30')
})

test('skills keep their usual spelling', () => {
  expect(skillText('sql')).toBe('SQL')
  expect(['sqs', 'go', 'fastapi'].map(skillText)).toEqual(['SQS', 'Go', 'FastAPI'])
  expect(skillText('stakeholder reporting')).toBe('Stakeholder reporting')
})
