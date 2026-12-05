export type Role = 'student' | 'admin'
export type Category = 'technical' | 'linguistic' | 'other'
export type EnrolmentStatus = 'in_progress' | 'earned'
export type VoucherStatus = 'pending' | 'approved' | 'rejected'
export type MessageStatus = 'unread' | 'read'
export type Choice = 'A' | 'B' | 'C' | 'D'

export interface PublicUser {
  id: number
  email: string
  firstname: string
  lastname: string
  role: Role
  createdAt: string // ISO
}

export interface Certification {
  id: number
  code: string
  name: string
  provider: string
  category: Category
  description: string | null
  mediaPath: string | null
}

export interface ContactMessage {
  id: number
  name: string
  surname: string
  email: string
  message: string
  status: MessageStatus
  submittedAt: string
}

export interface NewsImage {
  id: number
  name: string
  url: string // public S3 URL (tekup-media bucket)
  sizeBytes: number
  uploadedAt: string
}

/** Authenticator app setup: QR code (SVG data URI) and the key for manual entry. */
export interface AuthenticatorSetup {
  email: string
  qrSvg: string
  secret: string
}
