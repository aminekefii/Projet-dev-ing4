import { isApiError } from './errors'
import { request } from './http'
import type { Certification, Choice } from './types'

// White test: everything comes from Django (/api/white-test/<certId>/, students only). Django draws 5 questions
// from the bank, runs the 10 minute timer and keeps the attempts, so a test can be resumed after leaving the page.

export const TIME_LIMIT_SECONDS = 600
export const PASS_PCT = 70

export interface WhiteTestIntro {
  certification: Certification
  questionCount: number
  available: boolean
  /** A test already started and not finished: the student can resume it. */
  inProgress: { remainingSeconds: number } | null
}

/** 404 unknown cert; 403 not enrolled or progress < 100 (page redirects to the course, as v1). */
export async function getIntro(certId: number): Promise<WhiteTestIntro> {
  return request<WhiteTestIntro>('GET', `/api/white-test/${certId}/`)
}

/** Always a fresh test (a test still open is abandoned and replaced). 400 when the cert has no questions. */
export async function start(certId: number): Promise<void> {
  await request<unknown>('POST', `/api/white-test/${certId}/start/`)
}

export type TakeView =
  | { status: 'none' }
  | { status: 'submitted' }
  | { status: 'question'; index: number; total: number; question: string; choices: Record<Choice, string>; selected: Choice | null; remainingSeconds: number }

export async function current(certId: number): Promise<TakeView> {
  return request<TakeView>('GET', `/api/white-test/${certId}/current/`)
}

/** A timed-out answer is not stored (Django answers 'submitted'). `index` is the question the student saw: a stale
 * one (duplicate POST) is ignored and answered 'next'. No choice or no index → 400. */
export async function answer(certId: number, choice: Choice | null, index: number): Promise<'next' | 'submitted'> {
  return (await request<{ status: 'next' | 'submitted' }>('POST', `/api/white-test/${certId}/answer/`, { choice, index })).status
}

export interface ResultItem { question: string; choices: Record<Choice, string>; userAnswer: Choice | null; correctAnswer: Choice; isCorrect: boolean }
export interface ResultView { certification: Certification; correct: number; total: number; pct: number; passed: boolean; items: ResultItem[] }

/** null → no submitted test for this cert (page redirects to the intro). */
export async function result(certId: number): Promise<ResultView | null> {
  try {
    return await request<ResultView>('GET', `/api/white-test/${certId}/result/`)
  } catch (err) {
    if (isApiError(err, 404)) return null
    throw err
  }
}
