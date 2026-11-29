from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/front-desk/', views.front_desk, name='front_desk'),
    path('dashboard/provider/', views.provider, name='provider'),
]
