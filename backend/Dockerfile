# syntax=docker/dockerfile:1
# Django API served by gunicorn. Nginx (the web service) is the only thing talking to it.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Non-root user; it owns the folders the volumes are mounted on (static files, news uploads).
RUN useradd --create-home app \
    && mkdir -p staticfiles media/public media/courses \
    && chown -R app:app staticfiles media \
    && chmod +x docker-entrypoint.sh
USER app

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
