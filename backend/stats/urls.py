from django.urls import path

from . import views

urlpatterns = [
    path('dashboard/', views.StudentDashboardView.as_view()),
    path('admin-dashboard/', views.AdminDashboardView.as_view()),
    path('admin/', views.AdminStatsView.as_view()),
]
