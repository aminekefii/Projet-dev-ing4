import { createContext } from 'react'
import type { AuthenticatorSetup, LoginResult, PublicUser, SignupForm } from '../api'

export interface AuthValue {
  user: PublicUser | null
  ready: boolean
  /** A student without the authenticator app gets `{ setup }` instead of being signed in. */
  login(email: string, password: string): Promise<LoginResult>
  /** Creates the account; nobody is signed in until `confirmSetup`. */
  register(form: SignupForm): Promise<AuthenticatorSetup>
  confirmSetup(code: string): Promise<PublicUser>
  logout(): Promise<void>
}
export const AuthContext = createContext<AuthValue | null>(null)
