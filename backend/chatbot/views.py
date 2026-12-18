from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from contact.views import error

from .services import MAX_QUESTION, ChatbotUnavailable, ask


def valid_messages(data):
    """The conversation when it has the right shape and ends with a question, otherwise None."""
    messages = data.get('messages') if isinstance(data, dict) else None
    if not isinstance(messages, list) or not messages:
        return None
    for m in messages:
        # No 'system' role: the rules of the assistant only come from the server.
        if not isinstance(m, dict) or m.get('role') not in ('user', 'assistant') or not isinstance(m.get('content'), str):
            return None
    if messages[-1]['role'] != 'user' or not messages[-1]['content'].strip():
        return None
    return messages


# DRF only checks CSRF for signed-in users; visitors use this page too.
@method_decorator(csrf_protect, name='dispatch')
class ChatbotView(APIView):
    """POST /api/chatbot/ {messages: [{role, content}]} : the assistant's reply. Nothing is stored."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'chatbot'

    def throttled(self, request, wait):
        raise Throttled(detail='You are asking very quickly. Please wait a minute and try again.')

    def post(self, request):
        messages = valid_messages(request.data)
        if messages is None:
            return error('Please type a question.')
        if len(messages[-1]['content'].strip()) > MAX_QUESTION:
            return error(f'Your question is too long (max {MAX_QUESTION} characters).')
        try:
            return Response({'reply': ask(messages)})
        except ChatbotUnavailable:
            return error('The assistant is not available right now. Please use the contact form.',
                         status.HTTP_503_SERVICE_UNAVAILABLE)
