from django.urls import path

from . import views

urlpatterns = [
    path('', views.MessagesView.as_view(), name='messages'),
    path('<int:message_id>/', views.MessageDetailView.as_view(), name='message-detail'),
    path('<int:message_id>/mark-unread/', views.MarkUnreadView.as_view(), name='message-mark-unread'),
    path('<int:message_id>/delete/', views.DeleteMessageView.as_view(), name='message-delete'),
]
