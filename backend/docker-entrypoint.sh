#!/bin/sh
# Runs before gunicorn: wait for PostgreSQL, apply migrations, collect static files.
set -e

python - <<'PY'
import time
import django
from django.db import connection
from django.db.utils import OperationalError

django.setup()
for attempt in range(30):
    try:
        connection.ensure_connection()
        break
    except OperationalError:
        print('Waiting for the database...', flush=True)
        time.sleep(1)
else:
    raise SystemExit('Database not reachable after 30 s.')
PY

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec "$@"
