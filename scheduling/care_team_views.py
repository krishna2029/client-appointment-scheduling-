from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from accounts.models import User
from accounts.permissions import role_required

from .forms import SupportingProviderForm, VisitNoteForm
from .services import (
    add_supporting_provider, can_write_visit_notes, remove_supporting_provider,
    save_visit_note, visible_booked_appointments_for,
)


@role_required(User.Role.FRONT_DESK)
@require_POST
def supporting_provider_add(request, pk):
    form = SupportingProviderForm(request.POST)
    if form.is_valid():
        try:
            add_supporting_provider(actor=request.user, appointment_id=pk, provider_id=form.cleaned_data['provider'].pk)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, 'Supporting provider added.')
    else:
        messages.error(request, 'Choose an account with the Provider role.')
    return redirect('scheduling:appointment_detail', pk=pk)


@role_required(User.Role.FRONT_DESK)
@require_POST
def supporting_provider_remove(request, pk, provider_id):
    try:
        remove_supporting_provider(actor=request.user, appointment_id=pk, provider_id=provider_id)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, 'Supporting provider removed.')
    return redirect('scheduling:appointment_detail', pk=pk)


@role_required(User.Role.PROVIDER)
@require_http_methods(['GET', 'HEAD', 'POST'])
def visit_note_add(request, pk):
    return _note_form(request, pk)


@role_required(User.Role.PROVIDER)
@require_http_methods(['GET', 'HEAD', 'POST'])
def visit_note_edit(request, pk, note_id):
    return _note_form(request, pk, note_id)


def _note_form(request, pk, note_id=None):
    appointment = get_object_or_404(visible_booked_appointments_for(request.user), pk=pk)
    if not can_write_visit_notes(request.user, appointment):
        raise PermissionDenied('Visit notes on archived appointments are read-only.')
    note = None if note_id is None else get_object_or_404(appointment.visit_notes, pk=note_id, author=request.user)
    form = VisitNoteForm(
        request.POST if request.method == 'POST' else None,
        initial={'content': note.content} if note is not None else None,
    )
    if form.is_valid():
        try:
            save_visit_note(actor=request.user, appointment_id=pk, content=form.cleaned_data['content'], note_id=note_id)
        except ValidationError as error:
            form.add_error('content', error)
        else:
            messages.success(request, 'Visit note added.' if note is None else 'Visit note saved.')
            return redirect('scheduling:appointment_detail', pk=pk)
    return render(request, 'scheduling/visit_note_form.html', {'form': form, 'appointment': appointment, 'note': note})
