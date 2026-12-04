import { request, upload } from './http'
import type { PublicUser } from './types'

// Profile: everything comes from Django (/api/auth/profile/, students only). The photo is a URL ready for an <img>
// (served from /media/ in dev and Docker, S3 storage later).

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

export interface ProfileView {
  user: PublicUser
  studentId: string
  phone: string
  address: string
  photo: string | null
  earnedCount: number
  memberSince: number
}

export async function get(): Promise<ProfileView> {
  return request<ProfileView>('GET', '/api/auth/profile/')
}

/** Phone and address are trimmed by Django; empty clears them. Returns the success message. */
export async function update(fields: { phone: string; address: string }): Promise<string> {
  return (await request<{ message: string }>('POST', '/api/auth/profile/', fields)).message
}

/** Django checks the size (max 5 MB) and the real format (JPG, PNG, WEBP). Returns the success message. */
export async function updatePhoto(file: File): Promise<string> {
  return (await upload<{ message: string }>('/api/auth/profile/photo/', 'photo', file)).message
}
