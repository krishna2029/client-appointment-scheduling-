from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_safe

from accounts.models import User
from accounts.permissions import role_required

from .forms import PatientForm
from .models import Patient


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
def patient_create(request):
    return _patient_form(request)


@role_required(User.Role.FRONT_DESK)
@require_http_methods(['GET', 'HEAD', 'POST'])
def patient_edit(request, pk):
    return _patient_form(request, get_object_or_404(Patient, pk=pk))


def _patient_form(request, patient=None):
    data = request.POST if request.method == 'POST' else None
    form = PatientForm(data, instance=patient)
    if form.is_valid():
        saved_patient = form.save()
        return redirect('scheduling:patient_detail', pk=saved_patient.pk)
    return render(request, 'scheduling/patient_form.html', {'form': form, 'patient': patient})


@role_required(User.Role.FRONT_DESK)
@require_safe
def provider_list(request):
    providers = User.objects.filter(role=User.Role.PROVIDER).order_by('last_name', 'first_name', 'email')
    return render(request, 'scheduling/provider_list.html', {'providers': providers})
