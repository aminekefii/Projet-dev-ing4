from django.urls import path

from . import views

urlpatterns = [
    path('', views.NewsListView.as_view(), name='news'),
    path('<int:news_id>/delete/', views.DeleteNewsView.as_view(), name='news-delete'),
]
