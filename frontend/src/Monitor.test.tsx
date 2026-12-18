// @vitest-environment jsdom
import { afterEach, it, expect, vi } from 'vitest'
import {
  render,
  screen,
  fireEvent,
  cleanup,
  waitFor,
} from '@testing-library/react'
import { PublicMonitor, recordRun } from './SessionMonitor'
import { Analytics } from './Analytics'
afterEach(() => {
  cleanup()
  sessionStorage.clear()
  vi.unstubAllGlobals()
})
it('compares synthetic cases and clears local timings', () => {
  recordRun('Reply', 1200)
  render(<PublicMonitor />)
  fireEvent.change(screen.getByLabelText('Evaluation dataset'), {
    target: { value: 'challenge' },
  })
  const older = screen.getByRole('button', { name: 'Phase 17' })
  fireEvent.click(older)
  expect(older.getAttribute('aria-pressed')).toBe('true')
  fireEvent.click(screen.getByLabelText('Next error'))
  fireEvent.click(screen.getByText('This browser session'))
  screen.getByText('Reply')
  fireEvent.click(screen.getByText('Clear history'))
  screen.getByText(/No decisions yet/)
})
it('only fetches network activity on the operator tab', async () => {
  const fetcher = vi.fn(async () =>
    Response.json({
      checked: new Date().toISOString(),
      daily: [],
      routes: { notifications: 0, useful: 0, irrelevant: 0 },
      reports: [
        {
          source: 'extractive',
          outcome: 'verified',
          requests: 2,
          elapsed_ms: 70,
        },
      ],
    }),
  )
  vi.stubGlobal('fetch', fetcher)
  const view = render(<Analytics preview>{null}</Analytics>)
  expect(screen.queryByText('Live activity')).toBeNull()
  expect(fetcher).not.toHaveBeenCalled()
  view.rerender(
    <Analytics
      preview
      session={{ key: 'test', role: 'operator', agent_id: null }}
    >
      {null}
    </Analytics>,
  )
  fireEvent.click(screen.getByText('Live activity'))
  await screen.findByText(/35 ms mean/)
  fireEvent.click(screen.getByText('30 days'))
  await waitFor(() =>
    expect(fetcher).toHaveBeenCalledWith(
      '/api/v1/monitor?days=30',
      expect.anything(),
    ),
  )
})
