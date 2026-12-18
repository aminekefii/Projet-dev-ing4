import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { chatbot, type ChatMessage } from '../api'

const SUGGESTIONS = ['How do I sign up?', 'Which courses are open?']
const MAX_QUESTION = 500 // also in backend/chatbot/services.py

/** Assistant of the landing page: round button at the bottom right that opens a small chat. */
export function ChatWidget() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const rootRef = useRef<HTMLDivElement>(null)
  const logRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const toggleRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (open) inputRef.current?.focus()
  }, [open])

  useEffect(() => {
    const log = logRef.current
    if (log) log.scrollTop = log.scrollHeight
  }, [messages, busy, error, open])

  const close = () => {
    setOpen(false)
    toggleRef.current?.focus()
  }

  const ask = async (text: string) => {
    const question = text.trim()
    if (!question || busy) return
    const next: ChatMessage[] = [...messages, { role: 'user', content: question }]
    setMessages(next)
    setInput('')
    setError(null)
    setBusy(true)
    try {
      const reply = await chatbot.ask(next)
      setMessages([...next, { role: 'assistant', content: reply }])
    } catch (err) {
      // The question goes back in the input, unless something new was typed meanwhile.
      setMessages(messages)
      setInput(current => current || question)
      setError(err instanceof Error ? err.message : 'The assistant is not available right now.')
    } finally {
      setBusy(false)
      // Not when the visitor is already typing elsewhere, such as in the contact form.
      const active = document.activeElement
      if (active === document.body || rootRef.current?.contains(active)) inputRef.current?.focus()
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    void ask(input)
  }

  return (
    <div ref={rootRef} className="chat-widget" onKeyDown={e => { if (e.key === 'Escape' && open) close() }}>
      {open && (
        <section id="chat-panel" className="chat-panel" aria-label="TEK-UP Assistant">
          <header className="chat-head">
            <span>TEK-UP Assistant</span>
            <button type="button" onClick={close} aria-label="Close the chat"><i className="fa fa-times" aria-hidden="true"></i></button>
          </header>
          <div className="chat-log" ref={logRef} role="log" aria-live="polite">
            <p className="chat-msg assistant">Hi! Ask me anything about the platform.</p>
            {messages.map((m, i) => <p key={i} className={`chat-msg ${m.role}`}>{m.content}</p>)}
            {busy && <p className="chat-msg assistant">Typing…</p>}
            {error && <p className="chat-error" role="alert">{error} <Link to="/contact">Contact us</Link></p>}
            {messages.length === 0 && !busy && (
              <div className="chat-suggestions">
                {SUGGESTIONS.map(s => <button key={s} type="button" onClick={() => void ask(s)}>{s}</button>)}
              </div>
            )}
          </div>
          <form className="chat-form" onSubmit={onSubmit}>
            <input ref={inputRef} type="text" value={input} onChange={e => setInput(e.target.value)} maxLength={MAX_QUESTION}
              placeholder="Type a question…" aria-label="Your question" autoComplete="off" />
            <button type="submit" disabled={busy || !input.trim()} aria-label="Send"><i className="fa fa-paper-plane" aria-hidden="true"></i></button>
          </form>
          <p className="chat-note">AI answers can be wrong. Don't share personal information.</p>
        </section>
      )}
      <button ref={toggleRef} type="button" className="chat-toggle" onClick={() => (open ? close() : setOpen(true))}
        aria-expanded={open} aria-controls="chat-panel" aria-label={open ? 'Close the chat' : 'Open the chat'}>
        <i className={`fa ${open ? 'fa-times' : 'fa-comments'}`} aria-hidden="true"></i>
      </button>
    </div>
  )
}
