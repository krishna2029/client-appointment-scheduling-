(() => {
    const source = document.getElementById('dashboard-chart-data');
    if (!source || !window.Chart) return;

    const charts = JSON.parse(source.textContent);
    const theme = getComputedStyle(document.documentElement);
    const blue = theme.getPropertyValue('--clinic-blue').trim() || '#2563eb';
    const statusColors = charts.statuses.map(([label]) => {
        const key = label.toLowerCase().replaceAll(' ', '-');
        return theme.getPropertyValue(`--accent-${key}`).trim() || blue;
    });
    const font = theme.getPropertyValue('--bs-body-font-family').trim();
    if (font) window.Chart.defaults.font.family = font;
    window.Chart.defaults.color = theme.getPropertyValue('--clinic-muted').trim() || '#526176';
    const draw = (id, rows, type, options, color) => {
        const canvas = document.getElementById(id);
        if (!canvas) return;
        canvas.parentElement.hidden = false;
        new window.Chart(canvas, {
            type,
            data: {
                labels: rows.map(([label]) => label),
                datasets: [{
                    data: rows.map(([, value]) => value),
                    backgroundColor: color,
                    borderColor: color,
                    spanGaps: false,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                ...options,
            },
        });
    };

    const counts = { beginAtZero: true, ticks: { precision: 0 } };
    const breakdown = { indexAxis: 'y', scales: { x: counts, y: { grid: { display: false } } } };
    draw('provider-chart', charts.providers, 'bar', breakdown, blue);
    draw('status-chart', charts.statuses, 'bar', breakdown, statusColors);
    draw('weekly-chart', charts.weekly, 'line', {
        scales: { y: { min: 0, max: 100, ticks: { stepSize: 25, callback: value => `${value}%` } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: item => `${item.parsed.y}%` } } },
    }, blue);
})();
