import { request } from './http'

// Landing page assistant: Django asks Groq, so the API key never reaches the browser.

export interface ChatMessage { role: 'user' | 'assistant'; content: string }

/** The whole visible conversation, ending with the new question. Django keeps only the last messages. */
export async function ask(messages: ChatMessage[]): Promise<string> {
  return (await request<{ reply: string }>('POST', '/api/chatbot/', { messages })).reply
}
