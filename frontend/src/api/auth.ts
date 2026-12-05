import { ApiError, isApiError } from './errors'
import { request } from './http'
import type { AuthenticatorSetup, PublicUser } from './types'

// Sign up, sign in, sign out and the current session: all on Django (/api/auth/).

export interface SignupForm { firstname: string; lastname: string; email: string; password: string }

export const MIN_PASSWORD = 8

/** A student who has not set up the authenticator app yet gets its setup instead of a session. */
export type LoginResult = PublicUser | { setup: AuthenticatorSetup }

export async function login(email: string, password: string): Promise<LoginResult> {
  if (email.trim() === '' || password === '') throw new ApiError(400, 'Please enter both email and password.')
  try {
    return await request<PublicUser>('POST', '/api/auth/login/', { email: email.trim(), password })
  } catch (e) {
    const setup = isApiError(e, 409) ? (e.data as { setup?: AuthenticatorSetup } | null)?.setup : undefined
    if (setup) return { setup }
    throw e
  }
}

/** Creates a student account; it is signed in once the authenticator code is confirmed. */
export async function register(form: SignupForm): Promise<AuthenticatorSetup> {
  const data = await request<{ setup: AuthenticatorSetup }>('POST', '/api/auth/register/', {
    firstname: form.firstname.trim(), lastname: form.lastname.trim(), email: form.email.trim(), password: form.password,
  })
  return data.setup
}

/** The setup still pending in this browser (page refreshed), or null. */
export async function pendingSetup(): Promise<AuthenticatorSetup | null> {
  try {
    return (await request<{ setup: AuthenticatorSetup }>('GET', '/api/auth/authenticator/setup/')).setup
  } catch (e) {
    if (isApiError(e, 404)) return null
    throw e
  }
}

/** Checks the 6-digit code of the new authenticator and signs in. */
export async function confirmAuthenticator(code: string): Promise<PublicUser> {
  return request<PublicUser>('POST', '/api/auth/authenticator/confirm/', { code: code.trim() })
}

/** New password with the authenticator code. Returns the success message. */
export async function resetPassword(email: string, code: string, password: string): Promise<string> {
  const data = await request<{ message: string }>('POST', '/api/auth/password-reset/', {
    email: email.trim(), code: code.trim(), password,
  })
  return data.message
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
