from django.urls import path

from . import alert_views, appointment_views, calendar_views, care_team_views, schedule_views, views

app_name = 'scheduling'

urlpatterns = [
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/new/', views.patient_create, name='patient_create'),
    path('patients/<int:pk>/', views.patient_detail, name='patient_detail'),
    path('patients/<int:pk>/edit/', views.patient_edit, name='patient_edit'),
    path('providers/', views.provider_list, name='provider_list'),
    path('availability/', views.availability_list, name='availability_list'),
    path('availability/new/', views.availability_create, name='availability_create'),
    path('availability/bulk/', schedule_views.bulk_availability, name='bulk_availability'),
    path('availability/<int:pk>/', views.availability_detail, name='availability_detail'),
    path('availability/<int:pk>/edit/', views.availability_edit, name='availability_edit'),
    path('availability/<int:pk>/archive/', views.availability_archive, name='availability_archive'),
    path('availability/<int:pk>/restore/', views.availability_restore, name='availability_restore'),
    path('availability/<int:pk>/book/', appointment_views.appointment_book, name='appointment_book'),
    path('availability/<int:slot_pk>/patient/new/', views.patient_create, name='booking_patient_create'),
    path('appointments/', appointment_views.appointment_list, name='appointment_list'),
    path('calendar/', calendar_views.schedule_calendar, name='schedule_calendar'),
    path('calendar/events/', calendar_views.schedule_calendar_events, name='schedule_calendar_events'),
    path('appointments/alerts/', alert_views.appointment_alert_list, name='appointment_alert_list'),
    path('appointments/alerts/<int:pk>/dismiss/', alert_views.appointment_alert_dismiss, name='appointment_alert_dismiss'),
    path('appointments/export/', schedule_views.daily_schedule_csv, name='daily_schedule_csv'),
    path('appointments/<int:pk>/', appointment_views.appointment_detail, name='appointment_detail'),
    path('appointments/<int:pk>/status/', appointment_views.appointment_status, name='appointment_status'),
    path('appointments/<int:pk>/reassign/', appointment_views.appointment_reassign, name='appointment_reassign'),
    path('appointments/<int:pk>/archive/', appointment_views.appointment_archive, name='appointment_archive'),
    path('appointments/<int:pk>/restore/', appointment_views.appointment_restore, name='appointment_restore'),
    path('appointments/<int:pk>/supporting/add/', care_team_views.supporting_provider_add, name='supporting_provider_add'),
    path('appointments/<int:pk>/supporting/<int:provider_id>/remove/', care_team_views.supporting_provider_remove, name='supporting_provider_remove'),
    path('appointments/<int:pk>/notes/new/', care_team_views.visit_note_add, name='visit_note_add'),
    path('appointments/<int:pk>/notes/<int:note_id>/edit/', care_team_views.visit_note_edit, name='visit_note_edit'),
]
