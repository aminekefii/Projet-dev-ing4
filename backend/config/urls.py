"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Not /admin/: that path belongs to the React admin pages.
    path('django-admin/', admin.site.urls),
    path('api/auth/', include('accounts.urls')),
    path('api/messages/', include('contact.urls')),
    path('api/news/', include('news.urls')),
    path('api/white-test/', include('whitetest.urls')),
    path('api/vouchers/', include('vouchers.urls')),
    path('api/stats/', include('stats.urls')),
    path('api/', include('courses.urls')),
]

# Dev only (DEBUG): Django serves the uploaded files. Under Docker, Nginx or S3 serves them.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
