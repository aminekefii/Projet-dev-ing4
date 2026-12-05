import { request } from './http'

export interface MarkWatchedResult { progress: number; section: { id: number; total: number; watched: number } }

/** Django checks the 90 % rule itself from the playback position (seconds). */
export async function markWatched(videoId: number, position: number, duration: number): Promise<MarkWatchedResult> {
  return request<MarkWatchedResult>('POST', `/api/courses/videos/${videoId}/watched/`, { position, duration })
}
