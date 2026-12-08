#!/bin/sh
# Production start: bring the database up to date, then serve the API.
set -e

python manage.py migrate --noinput
python manage.py createcachetable
python manage.py collectstatic --noinput
python manage.py ensure_admin

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
