#!/bin/bash
# Container entrypoint for the Django backend image.
# - Waits for Postgres to accept connections (extra safety on top of compose
#   healthchecks; protects against transient slow boots).
# - Applies migrations and collects static files.
# - Execs the CMD (gunicorn for the web service, celery for the worker).

set -e

# Wait up to ~60s for Postgres to be reachable.
echo "[entrypoint] waiting for postgres at ${DB_HOST:-postgres}:${DB_PORT:-5432}..."
for i in $(seq 1 60); do
    if python -c "
import os, sys
import psycopg2
try:
    psycopg2.connect(
        dbname=os.environ['DB_NAME'],
        user=os.environ['DB_USER'],
        password=os.environ['DB_PASSWORD'],
        host=os.environ.get('DB_HOST', 'postgres'),
        port=os.environ.get('DB_PORT', '5432'),
        connect_timeout=2,
    ).close()
except Exception as e:
    sys.exit(1)
" >/dev/null 2>&1; then
        echo "[entrypoint] postgres is ready"
        break
    fi
    sleep 1
done

# Only the web container should run migrations / collectstatic. Other replicas
# (celery worker, future scaled web instances) skip these steps.
if [ "${RUN_DJANGO_BOOTSTRAP:-0}" = "1" ]; then
    echo "[entrypoint] applying migrations"
    python manage.py migrate --noinput
    echo "[entrypoint] collecting static"
    python manage.py collectstatic --noinput --clear
fi

exec "$@"
