from django.urls import path

from . import views

urlpatterns = [
    # admin/ avant <cert_id>/ : l'ordre reste explicite même si les types ne se chevauchent pas.
    path('admin/', views.AdminListView.as_view()),
    path('admin/<int:voucher_id>/', views.AdminActionView.as_view()),
    path('', views.StudentListView.as_view()),
    path('<int:cert_id>/request/', views.RequestView.as_view()),
]
