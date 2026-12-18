import logging

import groq
from django.conf import settings

from .knowledge import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

MAX_QUESTION = 500  # characters, also in frontend/src/components/ChatWidget.tsx
MAX_HISTORY = 6     # messages sent to Groq: its free quota counts tokens
MAX_CONTENT = 1000  # characters per message
TIMEOUT_SECONDS = 12


class ChatbotUnavailable(Exception):
    """No key, quota reached, network problem or empty answer."""


def clean(text):
    """Shortened, and without half emojis (lone surrogates), which cannot be sent as UTF-8."""
    return text.strip()[:MAX_CONTENT].encode('utf-8', 'replace').decode('utf-8')


def recent(messages):
    """The last messages, shortened, starting with a question of the visitor."""
    kept = messages[-MAX_HISTORY:]
    while kept[0]['role'] != 'user':
        kept = kept[1:]
    return [{'role': m['role'], 'content': clean(m['content'])} for m in kept]


def ask(messages):
    """Groq's answer to a checked conversation (it ends with the visitor's question)."""
    if not settings.GROQ_API_KEY:
        raise ChatbotUnavailable('no key')
    client = groq.Groq(api_key=settings.GROQ_API_KEY, timeout=TIMEOUT_SECONDS, max_retries=0)
    try:
        completion = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=[{'role': 'system', 'content': SYSTEM_PROMPT}, *recent(messages)],
            max_completion_tokens=800,  # includes the model's hidden reasoning
            reasoning_effort='low',
            include_reasoning=False,
        )
    except groq.GroqError as e:
        logger.warning('Groq request failed: %s', type(e).__name__)
        raise ChatbotUnavailable('request failed') from e
    # A web page instead of JSON (Wi-Fi login page) comes back as plain text, without choices.
    choices = getattr(completion, 'choices', None)
    reply = (choices[0].message.content or '').strip() if choices else ''
    if not reply:
        logger.warning('Groq returned an empty answer.')
        raise ChatbotUnavailable('empty answer')
    return reply
