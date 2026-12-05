import { request as http } from './http'

// Dashboards and statistics: everything comes from Django (/api/stats/).

export interface StudentDashboard { displayName: string; email: string; earned: number; inProgress: number; examReady: number }

/** examReady = progress 100 %, not earned yet, white test passed (the voucher can be requested). */
export async function dashboard(): Promise<StudentDashboard> {
  return http<StudentDashboard>('GET', '/api/stats/dashboard/')
}

export interface AdminDashboard { pendingVouchers: number; students: number; enrolments: number; unreadMessages: number }

export async function adminDashboard(): Promise<AdminDashboard> {
  return http<AdminDashboard>('GET', '/api/stats/admin-dashboard/')
}

export interface TopCert { code: string; name: string; provider: string; count: number; barPct: number }
export interface AdminStats {
  students: number
  catalogSize: number
  enrolments: number
  inProgress: number
  earned: number
  examReady: number
  vouchers: number
  pendingVouchers: number
  top: TopCert[]
}

export async function adminStats(): Promise<AdminStats> {
  return http<AdminStats>('GET', '/api/stats/admin/')
}
