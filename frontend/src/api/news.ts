import { request, upload as uploadFile } from './http'
import type { NewsImage } from './types'

// News images: everything comes from Django (/api/news/). The files themselves are served from /media/
// in dev, and from Nginx or S3 storage later; `url` is always ready to use in an <img>.

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024

/** Public. Newest first. */
export async function list(): Promise<NewsImage[]> {
  return request<NewsImage[]>('GET', '/api/news/')
}

/** Django checks the size (max 5 MB) and the real format (JPG, PNG, WEBP, GIF). Returns the success message. */
export async function upload(file: File): Promise<string> {
  return (await uploadFile<{ message: string }>('/api/news/', 'image', file)).message
}

export async function remove(id: number): Promise<string> {
  return (await request<{ message: string }>('POST', `/api/news/${id}/delete/`)).message
}
