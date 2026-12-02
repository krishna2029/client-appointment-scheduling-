#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --check
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:?Set PORT}" --workers 1 --threads 2 --access-logfile -
