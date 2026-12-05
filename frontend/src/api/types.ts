export type Role = 'student' | 'admin'
export type Category = 'technical' | 'linguistic' | 'other'
export type EnrolmentStatus = 'in_progress' | 'earned'
export type VoucherStatus = 'pending' | 'approved' | 'rejected'
export type MessageStatus = 'unread' | 'read'
export type Choice = 'A' | 'B' | 'C' | 'D'

export interface PublicUser {
  id: number
  email: string
  firstname: string | null
  lastname: string | null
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
  url: string // from Django: /media/news/... in dev, a storage URL later
  sizeBytes: number
  uploadedAt: string
}

