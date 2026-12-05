import { request } from './http'
import type { Category, Certification, EnrolmentStatus } from './types'

// Catalogue, inscription, "mes certifications" et annulation : tout vient de Django
// (/api/certifications/).

export interface Flash { type: 'success' | 'error' | 'info'; message: string }

export interface CatalogItem extends Certification { enrolled: boolean; featured: boolean }
export interface CatalogGroup { category: Category; label: string; items: CatalogItem[] }

export type MyFilter = 'all' | 'earned' | 'in_progress'

export interface MyCertification {
  certification: Certification
  status: EnrolmentStatus
  progress: number
  enrolledAt: string
  earnedAt: string | null
}

export interface MyCertificationsView {
  items: MyCertification[] // already filtered
  total: number // unfiltered count (drives the empty state)
  earned: number
  inProgress: number
  catalogSize: number
  available: number
}

export async function listCatalog(): Promise<CatalogGroup[]> {
  return request<CatalogGroup[]>('GET', '/api/certifications/catalog/')
}

/** Errors (closed certification, wrong password…) come back as ApiError(400). */
export async function enroll(certId: number, password: string): Promise<Flash> {
  return request<Flash>('POST', `/api/certifications/${certId}/enroll/`, { password })
}

export async function listMine(filter: MyFilter): Promise<MyCertificationsView> {
  return request<MyCertificationsView>('GET', `/api/certifications/mine/?filter=${filter}`)
}

/** Only in-progress enrolments can be cancelled. */
export async function cancel(certId: number): Promise<Flash> {
  return request<Flash>('POST', `/api/certifications/${certId}/cancel/`)
}
