#!/usr/bin/env sh
set -e

# Milestone 0: keep boot simple.
# Postgres readiness is handled by docker-compose healthcheck + depends_on.

python manage.py migrate --noinput

exec "$@"
