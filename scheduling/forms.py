from datetime import UTC, datetime, time, timedelta

from django import forms
from django.utils import timezone

from accounts.models import User

from .models import Appointment, Patient


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = ('name', 'phone', 'email')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'type': 'tel'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }


class AvailabilityForm(forms.Form):
    provider = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    starts_at = forms.DateTimeField(widget=forms.DateTimeInput(
        format='%Y-%m-%dT%H:%M:%S',
        attrs={'class': 'form-control', 'type': 'datetime-local', 'step': '1'},
    ))
    duration_minutes = forms.IntegerField(
        label='Duration (minutes)', min_value=1, max_value=Appointment.MAX_DURATION_MINUTES,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )

    def __init__(self, *args, actor, slot=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if slot is not None:
            self.initial.update(
                provider=slot.provider_id,
                starts_at=slot.starts_at,
                duration_minutes=slot.duration_minutes,
            )
        self.fields['starts_at'].label = f'Start ({timezone.get_current_timezone_name()})'
        providers = User.objects.filter(role=User.Role.PROVIDER).order_by('email')
        if actor.role == User.Role.PROVIDER:
            providers = providers.filter(pk=actor.pk)
            self.fields['provider'].widget = forms.HiddenInput()
            self.fields['provider'].required = False
            self.initial['provider'] = actor.pk
        self.fields['provider'].queryset = providers

    def clean_provider(self):
        return self.cleaned_data['provider'] or self.actor


class PatientChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, patient):
        return f'{patient.name} ({patient.phone})'


class BookingForm(forms.Form):
    patient = PatientChoiceField(
        queryset=Patient.objects.order_by('name', 'pk'),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )


class AppointmentStatusForm(forms.Form):
    status = forms.ChoiceField(choices=Appointment.Status.choices)
    cancellation_reason = forms.CharField(required=False)


class ReassignmentForm(forms.Form):
    provider = forms.ModelChoiceField(
        queryset=User.objects.filter(role=User.Role.PROVIDER).order_by('email'),
        label='New provider',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, appointment, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['provider'].queryset = self.fields['provider'].queryset.exclude(pk=appointment.provider_id)


class SupportingProviderForm(forms.Form):
    provider = forms.ModelChoiceField(
        queryset=User.objects.filter(role=User.Role.PROVIDER).order_by('email'),
        label='Supporting provider',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    def __init__(self, *args, appointment=None, **kwargs):
        super().__init__(*args, **kwargs)
        if appointment is not None:
            providers = self.fields['provider'].queryset
            self.fields['provider'].queryset = providers.exclude(pk=appointment.provider_id).exclude(
                supported_appointments=appointment,
            )


class VisitNoteForm(forms.Form):
    content = forms.CharField(
        label='Visit note',
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 6}),
    )


class SchedulingProviderChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, provider):
        return provider.get_full_name() or provider.email


class AppointmentListFilterForm(forms.Form):
    SORT_CHOICES = (
        ('date', 'Date and time (earliest first)'),
        ('-date', 'Date and time (latest first)'),
        ('status', 'Status (A–Z)'),
        ('-status', 'Status (Z–A)'),
        ('provider', 'Provider (A–Z)'),
        ('-provider', 'Provider (Z–A)'),
    )

    q = forms.CharField(
        label='Patient name', required=False, max_length=150,
        widget=forms.TextInput(attrs={'type': 'search', 'class': 'form-control'}),
    )
    provider = SchedulingProviderChoiceField(
        queryset=User.objects.none(), label='Scheduling provider', empty_label='All providers', required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    status = forms.ChoiceField(
        choices=[('', 'All statuses')] + [choice for choice in Appointment.Status.choices if choice[0] != Appointment.Status.AVAILABLE],
        required=False, widget=forms.Select(attrs={'class': 'form-select'}),
    )
    start_date = forms.DateField(
        required=False, input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
    )
    end_date = forms.DateField(
        required=False, input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
    )
    sort = forms.ChoiceField(
        label='Sort by', choices=SORT_CHOICES, required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    archived = forms.ChoiceField(choices=[('0', 'Active'), ('1', 'Archived')], required=False, widget=forms.HiddenInput)

    def __init__(self, *args, providers, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['provider'].queryset = providers

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get('start_date')
        end_date = cleaned.get('end_date')
        if start_date and end_date and start_date > end_date:
            self.add_error('end_date', 'End date must be on or after the start date.')
            return cleaned

        clinic_timezone = timezone.get_current_timezone()
        for field, date, days, boundary in (
            ('start_date', start_date, 0, 'start_at'), ('end_date', end_date, 1, 'before_at'),
        ):
            if date is not None:
                try:
                    midnight = datetime.combine(date + timedelta(days=days), time.min, tzinfo=clinic_timezone)
                    cleaned[boundary] = midnight.astimezone(UTC)
                except OverflowError:
                    self.add_error(field, 'Date is outside the supported range.')
        return cleaned
