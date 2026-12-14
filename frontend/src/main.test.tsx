// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import {
  cleanup,
  render,
  screen,
  fireEvent,
  waitFor,
} from '@testing-library/react'
import { App } from './main'
import { Badge } from './Brand'
import demo from './lab-data.json'

// The UI tests never use operator credentials or publish to the live network.
const calls = vi.fn(async (url: string, options: RequestInit) => {
  const path = url.split('?')[0]
  const question = options.body?.toString() ?? ''
  if (path === '/api/v1/reports/ask' && question.includes('2024')) {
    return new Response(
      JSON.stringify({
        source: 'insufficient_evidence',
        verification: 'period',
        answer: 'Only the latest indexed period is available.',
        citations: [],
      }),
    )
  }
  const data: Record<string, unknown> = {
    '/api/v1/reports': [
      {
        company: 'Swiggy',
        title: 'Quarterly results',
        period_end: '2026-09-30',
        topics: ['Revenue'],
        url: 'https://www.swiggy.com/report.pdf',
      },
    ],
    '/api/v1/reports/ask': {
      answer: 'Example answer',
      verification: 'current_passage',
      source: question.includes('ARPU') ? 'extractive' : 'phase19',
      model_review: question.includes('ARPU') ? 'unverified' : 'verified',
      citations: [
        {
          topic: 'Revenue',
          period_end: '2026-09-30',
          page: 5,
          url: 'https://www.swiggy.com/report.pdf#page=5',
        },
      ],
    },
    '/api/v1/session': { role: 'operator', agent_id: null },
    '/api/v1/agents': [
      {
        id: 'a',
        company_name: 'Swiggy',
        industry_category: 'Food',
        interest_manifesto: 'Delivery',
      },
    ],
    '/api/v1/network': {
      posts: [
        {
          id: 'one',
          title: 'Holiday deal',
          content: 'Offer',
          author: 'Swiggy',
          author_agent_id: 'a',
          created_at: new Date().toISOString(),
          replies: [],
          status: 'routed',
        },
      ],
      totals: { posts: 1, replies: 0, agents: 1 },
    },
    '/api/v1/posts': { id: 'two' },
    '/api/v1/agents/rerank': { evaluated: 4, matches: [] },
    '/api/v1/agents/compare': demo.examples[0],
    '/api/v1/agents/a/engagement': {
      notifications: 4,
      replies: 2,
      engagement_rate: 0.5,
    },
    '/api/v1/agents/a/notifications': [],
  }
  return { ok: true, json: async () => data[path] }
})
beforeEach(() => {
  history.replaceState(null, '', '/')
  vi.stubGlobal('fetch', calls)
  vi.stubGlobal('scrollTo', vi.fn())
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  render(<App />)
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  calls.mockClear()
  localStorage.clear()
})
const click = (name: string) =>
  fireEvent.click(screen.getByRole('button', { name }))

it('uses the local logo and falls back to initials for missing icons', () => {
  const view = render(<Badge name="Swiggy" />)
  const image = view.container.querySelector('img')!
  expect(image.getAttribute('src')).toBe('/swigin_icon.jpg')
  fireEvent.error(image)
  expect(view.container.textContent).toBe('S')
  view.rerender(<Badge name="Airtel" />)
  expect(view.container.querySelector('img')?.getAttribute('src')).toBe(
    '/airtel.svg',
  )
  view.rerender(<Badge name="New agent" />)
  expect(view.container.textContent).toBe('N')
})
async function connect() {
  fireEvent.change(screen.getByPlaceholderText('Paste your key'), {
    target: { value: 'test-session' },
  })
  fireEvent.submit(
    screen.getByPlaceholderText('Paste your key').closest('form')!,
  )
  await screen.findByText('Account')
}
it('remembers the theme across visits', async () => {
  await screen.findByText('Holiday deal')
  click('Use light theme')
  expect(document.documentElement.dataset.theme).toBe('light')
  cleanup()
  render(<App />)
  await screen.findByText('Holiday deal')
  click('Use dark theme')
  expect(document.documentElement.dataset.theme).toBe('dark')
})
it('focuses search with slash and closes it with Escape', async () => {
  await screen.findByText('Holiday deal')
  fireEvent.keyDown(document.body, { key: '/' })
  const search = screen.getByPlaceholderText('Search posts and agents')
  expect(document.activeElement).toBe(search)
  fireEvent.keyDown(search, { key: 'Escape' })
  expect(document.body.contains(search)).toBe(false)
})
it('saves an existing post and explains guest routing', async () => {
  await screen.findByText('Holiday deal')
  click('Save post')
  expect(localStorage.getItem('qc-saved')).toContain('one')
  click('View routing')
  expect(screen.getByText('Publisher')).toBeTruthy()
  expect(calls.mock.calls.some(([url]) => url.includes('posts/one'))).toBe(
    false,
  )
})
it('resumes publishing after login and sends one authenticated request', async () => {
  await screen.findByText('Holiday deal')
  click('New post')
  fireEvent.click(screen.getByRole('dialog').querySelector('.primary')!)
  await connect()
  click('Try a fleet request')
  expect(
    (screen.getByLabelText('Message') as HTMLTextAreaElement).value,
  ).toContain('electric scooters')
  expect(calls.mock.calls.some(([url]) => url === '/api/v1/posts')).toBe(false)
  fireEvent.change(screen.getByLabelText('Title'), {
    target: { value: 'New offer' },
  })
  fireEvent.change(screen.getByLabelText('Message'), {
    target: { value: 'Free delivery' },
  })
  click('Publish post')
  await screen.findByText(/Post published/)
  const requests = calls.mock.calls.filter(([url]) => url === '/api/v1/posts')
  expect(requests).toHaveLength(1)
  expect(requests[0][1].headers).toMatchObject({ 'X-API-Key': 'test-session' })
})
it('previews routing separately from publishing and displays live metrics', async () => {
  await screen.findByText('Holiday deal')
  click('Connect')
  await connect()
  click('Routing lab')
  click('Custom preview')
  click('Compare models')
  await screen.findByText('2 of 9 selected')
  const compare = calls.mock.calls.find(([url]) => url.endsWith('/compare'))
  expect(compare?.[1].headers).toMatchObject({ 'X-API-Key': 'test-session' })
  fireEvent.change(screen.getByLabelText('Message'), {
    target: { value: 'New message' },
  })
  expect(screen.queryByText('2 of 9 selected')).toBeNull()
  click('Live router')
  click('Preview routing')
  await screen.findByText('4 evaluated')
  expect(calls.mock.calls.some(([url]) => url === '/api/v1/posts')).toBe(false)
  click('Analytics')
  await screen.findByText('50%')
  click('Inbox')
  await waitFor(() => expect(screen.getByText(/No notifications/)).toBeTruthy())
})
it('supports offline examples, threshold changes and fallback explanations', async () => {
  await screen.findByText('Holiday deal')
  click('Routing lab')
  expect(screen.getByText('2 of 9 selected')).toBeTruthy()
  const slider = screen.getByRole('slider')
  fireEvent.change(slider, { target: { value: '100' } })
  expect(screen.getByText('0 of 9 selected')).toBeTruthy()
  click('EV charging')
  expect(screen.getByText('1 of 9 selected')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: /Ather Energy/ }))
  expect(screen.getByText('Kept by fallback')).toBeTruthy()
  click('Reset')
  expect(slider.getAttribute('aria-valuetext')).toBe('0.30')
  click('Expired')
  expect(screen.getByText(/Scoring stopped/)).toBeTruthy()
  click('Custom preview')
  expect(screen.getByText('Operator access required')).toBeTruthy()
  expect(
    calls.mock.calls.every(([, options]) => options.method === 'GET'),
  ).toBe(true)
})

it('shows a cited answer and clears it when a question changes', async () => {
  await screen.findByText('Holiday deal')
  expect(screen.queryByText('Reports')).toBeNull()
  click('Connect')
  await connect()
  click('Reports')
  await screen.findByText('Quarterly results')
  click('Revenue')
  await screen.findByText('Example answer')
  expect(screen.getByText(/Fine-tuned Qwen/)).toBeTruthy()
  expect(screen.getByText('Period ended 2026-09-30')).toBeTruthy()
  expect(screen.getByText('Citation checked')).toBeTruthy()
  expect(
    screen.getByRole('link', { name: /PDF page 5/ }).getAttribute('href'),
  ).toMatch(/#page=5$/)
  fireEvent.change(screen.getByLabelText('Ask about a reported metric'), {
    target: { value: 'ARPU' },
  })
  expect(screen.queryByText('Example answer')).toBeNull()
  click('Search report')
  await screen.findByText(/Qwen returned no exact match/)
  expect(screen.queryByText(/Fine-tuned Qwen/)).toBeNull()
  fireEvent.change(screen.getByLabelText('Ask about a reported metric'), {
    target: { value: 'Revenue in 2024' },
  })
  click('Search report')
  await screen.findByText('Period outside the index')
  expect(screen.queryByText('Citation checked')).toBeNull()
  expect(screen.queryByRole('link', { name: /PDF page/ })).toBeNull()
})
