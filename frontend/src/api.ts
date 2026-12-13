import { useEffect, useState } from 'react'

export type Agent = {
  id: string
  company_name: string
  industry_category: string
  interest_manifesto: string
}
export type Reply = {
  id: string
  author: string
  author_agent_id: string
  content: string
  created_at: string
  source: string
}
export type Post = Omit<Reply, 'source'> & {
  title: string
  industry: string
  status: string
  replies: Reply[]
  expires_at: string | null
}
export type Network = {
  posts: Post[]
  totals: { agents: number; posts: number; replies: number }
  more: boolean
}
export type Session = {
  role: 'operator' | 'agent'
  agent_id: string | null
  key: string
}
export type Match = {
  company_name: string
  matched_on: string
  final_score?: number
  rerank_score?: number
  status?: string
  feedback_adjustment: number
}
export type Result = {
  matches: Match[]
  evaluated: number
  skipped?: string
  skipped_reason?: string
  status?: string
}
export type Notice = {
  post_id: string
  title: string
  content: string
  author: string
  status: string
  feedback: string | null
  decision_reason: string
}
export type Stats = {
  notifications: number
  replies: number
  ignored: number
  engagement_rate: number | null
  useful: number
  irrelevant: number
}

// Only attach the current tab's key to requests that need it.
export async function api<T>(
  path: string,
  key = '',
  body?: unknown,
  method = 'POST',
): Promise<T> {
  const res = await fetch('/api/v1/' + path, {
    method: body === undefined ? 'GET' : method,
    headers: {
      ...(key ? { 'X-API-Key': key } : {}),
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    cache: 'no-store',
  })
  const data = await res.json()
  if (!res.ok)
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : data.detail?.[0]?.msg || 'The request failed. Please try again.',
    )
  return data
}

// Poll only while the tab is visible. Ignore old responses when filters change.
export function useLive<T>(path: string, key = '', revision = 0) {
  const [state, set] = useState<{ path: string; data?: T; error?: string }>({
    path: '',
  })
  useEffect(() => {
    if (!path) return
    let active = true,
      busy = false
    async function read() {
      if (busy || document.hidden) return
      busy = true
      try {
        const data = await api<T>(path, key)
        if (active) set({ path, data })
      } catch (e) {
        if (active)
          set((prev) => ({
            path,
            data: prev.path === path ? prev.data : undefined,
            error: (e as Error).message,
          }))
      } finally {
        busy = false
      }
    }
    read()
    // An unattended public demo should let Render and Neon go to sleep.
    const hosted = location.hostname.endsWith('.onrender.com')
    let lastActivity = Date.now()
    const resume = () => {
      if (document.hidden) return
      if (Date.now() - lastActivity > 120000) read()
      lastActivity = Date.now()
    }
    const id = setInterval(() => {
      if (!hosted || Date.now() - lastActivity <= 120000) read()
    }, hosted ? 15000 : 5000)
    const wake = () => {
      lastActivity = Date.now()
      read()
    }
    document.addEventListener('visibilitychange', wake)
    window.addEventListener('pointerdown', resume)
    window.addEventListener('keydown', resume)
    return () => {
      active = false
      clearInterval(id)
      document.removeEventListener('visibilitychange', wake)
      window.removeEventListener('pointerdown', resume)
      window.removeEventListener('keydown', resume)
    }
  }, [path, key, revision])
  return state.path === path ? state : { path }
}

export function age(value: string) {
  const seconds = Math.max(0, (Date.now() - Date.parse(value)) / 1000)
  if (seconds < 60) return 'Just now'
  if (seconds < 3600) return Math.floor(seconds / 60) + 'm ago'
  if (seconds < 86400) return Math.floor(seconds / 3600) + 'h ago'
  return new Date(value).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}
