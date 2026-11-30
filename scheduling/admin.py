from django.contrib import admin

from accounts.models import User

from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'email')
    search_fields = ('name', 'phone')

    def has_view_permission(self, request, obj=None):
        return request.user.role != User.Role.PROVIDER and super().has_view_permission(request, obj)

    def has_add_permission(self, request):
        return request.user.role != User.Role.PROVIDER and super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        return request.user.role != User.Role.PROVIDER and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False
