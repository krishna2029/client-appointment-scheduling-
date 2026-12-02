(() => {
    const container = document.getElementById('schedule-calendar');
    if (!container || !window.FullCalendar) return;
    const timeZone = container.dataset.timezone;
    if (timeZone !== 'UTC' && (!window.luxon || !window.FullCalendar.Luxon3)) return;

    const provider = document.getElementById('calendar-provider');
    const message = document.getElementById('calendar-message');
    const calendar = new window.FullCalendar.Calendar(container, {
        timeZone,
        firstDay: 1,
        initialView: window.matchMedia('(max-width: 767.98px)').matches ? 'timeGridDay' : 'timeGridWeek',
        headerToolbar: { left: 'prev,next today', center: 'title', right: 'dayGridMonth,timeGridWeek,timeGridDay' },
        editable: false,
        selectable: false,
        allDaySlot: false,
        height: 'auto',
        eventDisplay: 'block',
        events: {
            url: container.dataset.eventsUrl,
            extraParams: () => provider.value ? { provider: provider.value } : {},
        },
        loading(active) {
            if (active) message.textContent = 'Loading schedule…';
        },
        eventSourceSuccess(events) {
            message.textContent = events.length ? '' : 'No appointments or slots in this range.';
            return events;
        },
        eventSourceFailure() {
            message.textContent = 'Could not load this schedule. Try again or open a table view.';
        },
    });

    provider.addEventListener('change', () => calendar.refetchEvents());
    calendar.render();
})();
