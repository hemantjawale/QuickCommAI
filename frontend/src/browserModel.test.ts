import { expect, it, vi } from 'vitest'
import type { Wllama } from '@wllama/wllama'

vi.stubGlobal('document', { baseURI: 'https://example.org/QuickCommAI/' })
const { verifiedBlob, decide } = await import('./browserModel')

it('rejects a corrupt model before loading it into the worker', async () => {
  const sha = 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
  const blob = await verifiedBlob(new Response('abc'), sha, 'test', vi.fn())
  expect(await blob.text()).toBe('abc')
  await expect(
    verifiedBlob(new Response('xyz'), sha, 'test', vi.fn()),
  ).rejects.toThrow('verification')
  await expect(
    verifiedBlob(new Response('', { status: 403 }), sha, 'test', vi.fn()),
  ).rejects.toThrow('download')
})

it('uses the adapter and refuses generated claims outside the decision vocabulary', async () => {
  const createCompletion = vi.fn()
  const model = { createCompletion } as unknown as Wllama
  const row = {
    company: 'Swiggy',
    period_end: '2026-09-30',
    page: 5,
    text: 'Revenue was reported.',
    topic: 'Revenue',
    url: 'https://example.org/report.pdf',
  }
  createCompletion.mockResolvedValueOnce({ choices: [{ text: 'REPLY' }] })
  expect(await decide(model, row)).toBe('REPLY')
  expect(createCompletion).toHaveBeenCalledWith(
    expect.objectContaining({
      max_tokens: 6,
      lora: [{ id: 0, scale: 1 }],
      prompt: expect.stringContaining(row.text),
    }),
  )
  createCompletion.mockResolvedValueOnce({
    choices: [{ text: 'REPLY with a fabricated figure' }],
  })
  await expect(decide(model, row)).rejects.toThrow('Unexpected')
})

it('retries interrupted ranges and checks part contents', async () => {
  const { rangePart } = await import('./browserModel')
  const get = vi
    .fn()
    .mockRejectedValueOnce(new Error('interrupted'))
    .mockResolvedValueOnce(new Response('xyz', { status: 206 }))
    .mockResolvedValueOnce(new Response('abc', { status: 206 }))
  vi.stubGlobal('fetch', get)
  try {
    const part = await rangePart(
      4,
      6,
      'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
    )
    expect(await part.text()).toBe('abc')
    expect(get).toHaveBeenCalledTimes(3)
    expect(get.mock.calls[0][1].headers.Range).toBe('bytes=4-6')
  } finally {
    vi.unstubAllGlobals()
  }
})
