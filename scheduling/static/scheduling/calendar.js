(() => {
    const container = document.getElementById('schedule-calendar');
    if (!container || !window.FullCalendar) return;
    const timeZone = container.dataset.timezone;
    if (timeZone !== 'UTC' && (!window.luxon || !window.FullCalendar.Luxon3)) return;

    const provider = document.getElementById('calendar-provider');
    const message = document.getElementById('calendar-message');
    const compact = window.matchMedia('(max-width: 767.98px)').matches;
    const clockFormat = { hour: '2-digit', minute: '2-digit', hour12: false };
    const statuses = new Map([...document.querySelectorAll('[data-event-color]')]
        .map(item => [item.dataset.eventColor, item.dataset.eventStatus]));
    const calendar = new window.FullCalendar.Calendar(container, {
        timeZone,
        firstDay: 1,
        initialView: compact ? 'timeGridDay' : 'timeGridWeek',
        headerToolbar: { left: 'prev,next today', center: 'title', right: 'dayGridMonth,timeGridWeek,timeGridDay' },
        editable: false,
        selectable: false,
        allDaySlot: false,
        height: compact ? 540 : 640,
        eventDisplay: 'block',
        eventMinHeight: 22,
        slotEventOverlap: false,
        slotLabelFormat: clockFormat,
        eventTimeFormat: clockFormat,
        views: {
            timeGridDay: { displayEventTime: !compact },
            timeGridWeek: { displayEventEnd: false },
        },
        eventClassNames({ event }) {
            const status = statuses.get(event.backgroundColor);
            return status ? ['clinic-event', `status--${status}`] : [];
        },
        eventDidMount({ el, event }) {
            el.title = event.title;
        },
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
