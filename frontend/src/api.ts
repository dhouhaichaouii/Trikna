import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

export const apiRoot = '/api/v1'
export const getToken = () => sessionStorage.getItem('trikna-token')

export async function call<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const headers = new Headers()
  const token = getToken()
  if (token) headers.set('Authorization', 'Bearer ' + token)
  if (body !== undefined && !(body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const response = await fetch(apiRoot + path, { method, headers, body: body instanceof FormData ? body : JSON.stringify(body) })
  if (!response.ok) {
    const message = await response.json().catch(() => ({}))
    throw Error(typeof message.detail === 'string' ? message.detail : message.detail?.[0]?.msg || response.statusText)
  }
  return response.json()
}

export function useApi<T>(path: string, enabled = true, interval?: number) {
  return useQuery({ queryKey: [path], queryFn: () => call<T>(path), enabled, retry: false, refetchInterval: interval })
}

export async function download(path: string, name: string) {
  const result = await fetch(apiRoot + path, { headers: { Authorization: 'Bearer ' + getToken() } })
  if (!result.ok) throw Error(result.statusText)
  const url = URL.createObjectURL(await result.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 3000)
}

export function useStream(expert: boolean, enabled = true) {
  const client = useQueryClient()
  const [connected, setConnected] = useState(false)
  useEffect(() => {
    if (!enabled) return
    let dead = false, socket: WebSocket, reconnect: number, heartbeat: number, flush: number | undefined
    const refresh = () => {
      if (flush !== undefined) return
      flush = window.setTimeout(() => {
        flush = undefined
        void client.invalidateQueries({ predicate: query => !String(query.queryKey[0]).includes('/simulation/') })
      }, 200)
    }
    const connect = () => {
      const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(scheme + '//' + location.host + '/ws/monitoring' + (expert ? '' : '?scope=public'))
      const arm = () => {
        clearTimeout(heartbeat)
        heartbeat = window.setTimeout(() => socket.close(), 23000)
      }
      socket.onopen = () => {
        if (expert) socket.send(JSON.stringify({ token: getToken() }))
        arm()
      }
      socket.onmessage = event => {
        arm()
        const type = JSON.parse(event.data).type
        if (type === 'connected') setConnected(true)
        if (type === 'simulation.status_changed') void client.invalidateQueries({ queryKey: ['/simulation/status'] })
        if (type !== 'heartbeat') refresh()
      }
      socket.onclose = () => {
        clearTimeout(heartbeat)
        if (!dead) {
          setConnected(false)
          reconnect = window.setTimeout(connect, 1800)
        }
      }
    }
    connect()
    return () => { dead = true; clearTimeout(reconnect); clearTimeout(heartbeat); clearTimeout(flush); socket.close() }
  }, [client, expert, enabled])
  return connected
}

export const formatTime = (value?: string | null) => value ? new Date(value).toLocaleString(document.documentElement.lang, { dateStyle: 'short', timeStyle: 'medium' }) : '—'
export const optional = (value: unknown, unit = '') => value == null ? '—' : String(value) + unit
