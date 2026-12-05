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
python manage.py createcachetable  # shared cache (sign-in code limits)
python manage.py collectstatic --noinput
python manage.py setup_storage

# Demo data (all seed commands can be run again without duplicates).
# Same values as the settings' env_bool: true / 1 / yes / on, any case.
case "$(printf '%s' "$DJANGO_SEED_DEMO" | tr '[:upper:]' '[:lower:]')" in true|1|yes|on) SEED=1 ;; *) SEED= ;; esac
if [ -n "$SEED" ]; then
    python manage.py seed_demo_users
    python manage.py seed_courses
    python manage.py seed_questions
    python manage.py seed_messages
    python manage.py seed_news
fi

exec "$@"
