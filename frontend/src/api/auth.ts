import { ApiError, isApiError } from './errors'
import { request } from './http'
import type { PublicUser } from './types'

// Sign up, sign in, sign out and the current session: all on Django (/api/auth/).

export interface SignupForm { firstname: string; lastname: string; email: string; password: string }

export const MIN_PASSWORD = 8

export async function login(email: string, password: string): Promise<PublicUser> {
  if (email.trim() === '' || password === '') throw new ApiError(400, 'Please enter both email and password.')
  return request<PublicUser>('POST', '/api/auth/login/', { email: email.trim(), password })
}

/** Creates a student account in Django and signs it in. */
export async function register(form: SignupForm): Promise<PublicUser> {
  return request<PublicUser>('POST', '/api/auth/register/', {
    firstname: form.firstname.trim(), lastname: form.lastname.trim(), email: form.email.trim(), password: form.password,
  })
}

export async function logout(): Promise<void> {
  // Best effort: the caller clears the signed-in user even if the server can't be reached.
  try {
    await request('POST', '/api/auth/logout/')
  } catch {
    // Server unreachable: nothing more to do here.
  }
}

/** The signed-in user, or null when nobody is signed in. */
export async function currentUser(): Promise<PublicUser | null> {
  try {
    return await request<PublicUser>('GET', '/api/auth/me/')
  } catch (e) {
    if (isApiError(e, 401) || isApiError(e, 403)) return null
    throw e
  }
}

/** Re-checks the signed-in user's password (enrolment and voucher approval ask for it). */
export async function verifyPassword(password: string): Promise<boolean> {
  try {
    await request('POST', '/api/auth/verify-password/', { password })
    return true
  } catch (e) {
    if (isApiError(e, 400)) return false
    throw e
  }
}
