import { formatDate } from '../lib/format'
import { refreshMirror } from './certifications'
import { request as http } from './http'
import type { Certification, VoucherStatus } from './types'

// Vouchers: everything comes from Django (/api/vouchers/). The student list, the request, the admin list and the
// admin actions are server side; the mailto link is built here after an approval.

export type VoucherState = VoucherStatus | 'earned'

export interface ReadyCourse {
  certification: Certification
  progress: number
  voucher: VoucherState | null
  whiteTest: 'passed' | 'not_passed' | 'unavailable'
}

export async function listReady(): Promise<ReadyCourse[]> {
  const rows = await http<ReadyCourse[]>('GET', '/api/vouchers/')
  // Le tableau de bord lit encore le mock : on y recopie les inscriptions (obtenues comprises).
  try { await refreshMirror() } catch { /* best effort */ }
  return rows
}

/** 403 when not enrolled, below 100 % or white test not passed; 404 unknown certification. */
export async function request(certId: number): Promise<void> {
  await http<unknown>('POST', `/api/vouchers/${certId}/request/`)
}

export type VoucherFilter = 'all' | VoucherState
export type VoucherAction = 'approve' | 'reject' | 'reset' | 'earn'

export interface AdminVoucherRow {
  id: number
  status: VoucherState
  requestedAt: string
  student: { email: string; firstname: string | null; lastname: string | null }
  certification: { code: string; name: string; provider: string }
}
export interface AdminVoucherList { rows: AdminVoucherRow[]; counts: Record<VoucherFilter, number> }

export async function listAll(filter: VoucherFilter): Promise<AdminVoucherList> {
  return http<AdminVoucherList>('GET', `/api/vouchers/admin/?filter=${filter}`)
}

export interface VoucherMailto { href: string; email: string }

function buildMailto(email: string, studentName: string, certName: string): VoucherMailto {
  const expiration = formatDate(new Date(Date.now() + 10 * 86_400_000).toISOString())
  const subject = `Your TEK-UP Voucher — ${certName}`
  const body = [
    `Dear ${studentName},`,
    '',
    'Congratulations on successfully passing the certification requirements.',
    '',
    'Please find below your voucher information for the certificate:',
    '',
    '---',
    '',
    'Voucher Code: [INSERT VOUCHER CODE]',
    `Certificate: ${certName}`,
    `Expiration Date: ${expiration}`,
    '----------------------------------',
    '',
    'You can use this voucher to complete your certification process according to the provided instructions.',
    '',
    'If you have any questions or need assistance, feel free to contact us.',
    '',
    'Best regards,',
    'TEKUP Certified Student Office',
  ].join('\n')
  return { email, href: `mailto:${encodeURIComponent(email)}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}` }
}

/** approve needs the logged-in admin's own password, checked by Django in this same request (400 when wrong).
 * `row` gives the student and certification for the mailto after an approval. */
export async function setStatus(id: number, action: 'approve', adminPassword: string, row: AdminVoucherRow): Promise<{ mailto: VoucherMailto | null }>
export async function setStatus(id: number, action: VoucherAction, adminPassword?: string, row?: AdminVoucherRow): Promise<{ mailto: VoucherMailto | null }>
export async function setStatus(
  id: number, action: VoucherAction, adminPassword = '', row?: AdminVoucherRow,
): Promise<{ mailto: VoucherMailto | null }> {
  if (action === 'approve' && !row) throw new Error('setStatus: approve needs the row.')
  await http<unknown>('POST', `/api/vouchers/admin/${id}/`, action === 'approve' ? { action, password: adminPassword } : { action })
  if (action !== 'approve' || !row) return { mailto: null }
  const name = [row.student.firstname, row.student.lastname].filter(Boolean).join(' ') || row.student.email
  return { mailto: buildMailto(row.student.email, name, row.certification.name) }
}
