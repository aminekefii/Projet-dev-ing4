export class ApiError extends Error {
  readonly status: number
  /** The parsed response body (e.g. the authenticator setup sent with a 409). */
  readonly data: unknown
  constructor(status: number, message: string, data: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.data = data
  }
}

export function isApiError(e: unknown, status?: number): e is ApiError {
  return e instanceof ApiError && (status === undefined || e.status === status)
}
