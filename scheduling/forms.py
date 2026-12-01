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
