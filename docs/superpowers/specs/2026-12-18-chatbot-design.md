# Landing page chatbot: design

Date: 2026-12-18. Status: approved by the user in conversation. Size: small change.

## Why
The project brief we were given asks for a chatbot. It is a demo: visitors of the landing page ask questions
about the platform and get a short answer.

## Goals
- Round icon at the bottom right of the landing page (`/`), opening a small chat panel.
- Answers about the platform: sign-up, authenticator, courses, white test, vouchers, contact.
- The site keeps working when the chatbot cannot answer.

## Non-goals
- No live data: the knowledge is a fixed text, updated by hand.
- No stored conversations, no chat on other pages, no streaming.

## Approaches
1. **React -> Django -> Groq (picked; the user proposed Groq).** The key stays on the server; needs internet.
2. React -> Groq directly: less code, but every visitor could read the key. Rejected.
3. Prepared answers only: free and offline, but no free wording. Rejected.

## Design
- `POST /api/chatbot/` `{messages: [{role: "user"|"assistant", content}]}` -> `{reply}`. Public, CSRF checked.
- Validation: last message from the user, 1 to 500 characters; only the last 6 messages are sent to Groq,
  each cut to 1000 characters. Any other role is refused (the browser cannot send a system message). Bad body: 400.
- 5 questions per minute per address (DRF throttle, shared database cache).
- Groq: `openai/gpt-oss-120b` (setting `GROQ_MODEL`), low reasoning effort, reasoning not returned,
  12 s timeout, no retry.
- No key, quota reached, network error or empty answer: 503 with a friendly message; the panel links to `/contact`.
- The prompt: platform facts, only PCEP and PCAP open, short plain-text answers in the visitor's language, polite
  refusal of other topics, "use the contact form" when unknown. It holds no secret and no demo account.
- Panel: site colours (#0b2342, #c9a44a), two suggested questions, Escape closes, full width on phones.
  Replies are shown as plain text, never HTML. A refresh clears the chat.

## Constraints
- `GROQ_API_KEY` in `.env` (never in Git). Docs seen on 2026-12-18 list 10 requests/min, 100/day, 8K tokens/min
  for the model (plan column not confirmed): keep the prompt short.
- Tests never call Groq.

## Left to the builder
Wording of the prompt and messages, exact sizes, file layout inside the `chatbot` app.
