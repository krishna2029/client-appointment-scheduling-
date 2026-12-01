from django.urls import path

from . import views

app_name = 'scheduling'

urlpatterns = [
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/new/', views.patient_create, name='patient_create'),
    path('patients/<int:pk>/', views.patient_detail, name='patient_detail'),
    path('patients/<int:pk>/edit/', views.patient_edit, name='patient_edit'),
    path('providers/', views.provider_list, name='provider_list'),
    path('availability/', views.availability_list, name='availability_list'),
    path('availability/new/', views.availability_create, name='availability_create'),
    path('availability/<int:pk>/', views.availability_detail, name='availability_detail'),
    path('availability/<int:pk>/edit/', views.availability_edit, name='availability_edit'),
    path('availability/<int:pk>/archive/', views.availability_archive, name='availability_archive'),
    path('availability/<int:pk>/restore/', views.availability_restore, name='availability_restore'),
]
