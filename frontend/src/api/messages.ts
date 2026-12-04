import { request } from './http'
import type { ContactMessage, MessageStatus } from './types'

// Contact form and admin inbox: everything comes from Django (/api/messages/).

export interface ContactForm { name: string; surname: string; email: string; message: string }

/** Open to everyone. A signed-in student's name and email come from their account; posted values are ignored (as v1). */
export async function send(form: ContactForm): Promise<void> {
  await request<unknown>('POST', '/api/messages/', form)
}

export type MessageFilter = 'all' | MessageStatus
export interface MessageList { rows: ContactMessage[]; counts: Record<MessageFilter, number> }

export async function list(filter: MessageFilter): Promise<MessageList> {
  return request<MessageList>('GET', `/api/messages/?filter=${filter}`)
}

/** Opening a message marks it read (as v1). 404 → page redirects to the list. */
export async function get(id: number): Promise<ContactMessage> {
  return request<ContactMessage>('GET', `/api/messages/${id}/`)
}

export async function remove(id: number): Promise<void> {
  await request<null>('POST', `/api/messages/${id}/delete/`)
}

export async function markUnread(id: number): Promise<void> {
  await request<null>('POST', `/api/messages/${id}/mark-unread/`)
}
