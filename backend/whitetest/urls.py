from django.urls import path

from . import views

urlpatterns = [
    path('<int:cert_id>/', views.IntroView.as_view()),
    path('<int:cert_id>/start/', views.StartView.as_view()),
    path('<int:cert_id>/current/', views.CurrentView.as_view()),
    path('<int:cert_id>/answer/', views.AnswerView.as_view()),
    path('<int:cert_id>/result/', views.ResultView.as_view()),
]
