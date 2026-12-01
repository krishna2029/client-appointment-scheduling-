from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts.models import User
from accounts.permissions import role_required

from .forms import AvailabilityForm, PatientForm
from .models import Patient
from .services import availability_for, save_availability, set_availability_archived


@role_required(User.Role.FRONT_DESK)
@require_safe
def patient_list(request):
    query = request.GET.get('q', '').strip()
    patients = Patient.objects.order_by('name', 'pk')
    if query:
        patients = patients.filter(Q(name__icontains=query) | Q(phone__icontains=query))
    return render(request, 'scheduling/patient_list.html', {'patients': patients, 'query': query})


@role_required(User.Role.FRONT_DESK)
@require_safe
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, 'scheduling/patient_detail.html', {'patient': patient})


@role_required(User.Role.FRONT_DESK)
@require_http_methods(['GET', 'HEAD', 'POST'])
def patient_create(request, slot_pk=None):
    if slot_pk is not None:
        get_object_or_404(availability_for(request.user), pk=slot_pk, is_archived=False)
    return _patient_form(request, slot_pk=slot_pk)


@role_required(User.Role.FRONT_DESK)
@require_http_methods(['GET', 'HEAD', 'POST'])
def patient_edit(request, pk):
    return _patient_form(request, get_object_or_404(Patient, pk=pk))


def _patient_form(request, patient=None, slot_pk=None):
    data = request.POST if request.method == 'POST' else None
    form = PatientForm(data, instance=patient)
    if form.is_valid():
        saved_patient = form.save()
        if slot_pk is not None:
            booking_url = reverse('scheduling:appointment_book', args=[slot_pk])
            return redirect(f'{booking_url}?patient={saved_patient.pk}')
        return redirect('scheduling:patient_detail', pk=saved_patient.pk)
    return render(request, 'scheduling/patient_form.html', {'form': form, 'patient': patient, 'slot_pk': slot_pk})


@role_required(User.Role.FRONT_DESK)
@require_safe
def provider_list(request):
    providers = User.objects.filter(role=User.Role.PROVIDER).order_by('last_name', 'first_name', 'email')
    return render(request, 'scheduling/provider_list.html', {'providers': providers})


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
def availability_list(request):
    archived = request.GET.get('archived') == '1'
    slots = availability_for(request.user).filter(is_archived=archived)
    slots = slots.select_related('provider').order_by('starts_at', 'pk')
    return render(request, 'scheduling/availability_list.html', {'slots': slots, 'archived': archived})


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_safe
def availability_detail(request, pk):
    slot = get_object_or_404(availability_for(request.user).select_related('provider'), pk=pk)
    return render(request, 'scheduling/availability_detail.html', {'slot': slot})


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_http_methods(['GET', 'HEAD', 'POST'])
def availability_create(request):
    return _availability_form(request)


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_http_methods(['GET', 'HEAD', 'POST'])
def availability_edit(request, pk):
    slot = get_object_or_404(availability_for(request.user), pk=pk)
    return _availability_form(request, slot)


def _availability_form(request, slot=None):
    data = request.POST if request.method == 'POST' else None
    form = AvailabilityForm(data, actor=request.user, slot=slot)
    if form.is_valid():
        try:
            saved_slot = save_availability(
                actor=request.user,
                slot_id=slot.pk if slot is not None else None,
                provider_id=form.cleaned_data['provider'].pk,
                starts_at=form.cleaned_data['starts_at'],
                duration_minutes=form.cleaned_data['duration_minutes'],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            return redirect('scheduling:availability_detail', pk=saved_slot.pk)
    return render(request, 'scheduling/availability_form.html', {'form': form, 'slot': slot})


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_POST
def availability_archive(request, pk):
    return _archive_availability(request, pk, archived=True)


@role_required(User.Role.FRONT_DESK, User.Role.PROVIDER)
@require_POST
def availability_restore(request, pk):
    return _archive_availability(request, pk, archived=False)


def _archive_availability(request, pk, *, archived):
    try:
        slot = set_availability_archived(actor=request.user, slot_id=pk, archived=archived)
    except ValidationError as error:
        slot = get_object_or_404(availability_for(request.user).select_related('provider'), pk=pk)
        return render(request, 'scheduling/availability_detail.html', {
            'slot': slot, 'errors': error.messages,
        }, status=409)
    return redirect('scheduling:availability_detail', pk=slot.pk)
