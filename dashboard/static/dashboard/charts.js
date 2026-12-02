(() => {
    const source = document.getElementById('dashboard-chart-data');
    if (!source || !window.Chart) return;

    const charts = JSON.parse(source.textContent);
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
    draw('provider-chart', charts.providers, 'bar', { indexAxis: 'y', scales: { x: counts } }, '#0f766e');
    draw('status-chart', charts.statuses, 'bar', { indexAxis: 'y', scales: { x: counts } }, '#1d4ed8');
    draw('weekly-chart', charts.weekly, 'line', {
        scales: { y: { min: 0, max: 100, ticks: { callback: value => `${value}%` } } },
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: item => `${item.parsed.y}%` } } },
    }, '#1d4ed8');
})();
