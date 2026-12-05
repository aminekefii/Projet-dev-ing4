from django.urls import path

from . import views

urlpatterns = [
    path('csrf/', views.CsrfView.as_view(), name='csrf'),
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('authenticator/setup/', views.AuthenticatorSetupView.as_view(), name='authenticator-setup'),
    path('authenticator/confirm/', views.AuthenticatorConfirmView.as_view(), name='authenticator-confirm'),
    path('password-reset/', views.PasswordResetView.as_view(), name='password-reset'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('me/', views.MeView.as_view(), name='me'),
    path('verify-password/', views.VerifyPasswordView.as_view(), name='verify-password'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('profile/photo/', views.ProfilePhotoView.as_view(), name='profile-photo'),
]
