#!/bin/sh
set -e

# One-time seed: copy the bundled local database into the persistent volume.
# Runs only if /data/.seeded does not exist yet, so later deploys never overwrite live data.
if [ -f seed/seed.db ] && [ ! -f /data/.seeded ]; then
    if [ -f "$DB_PATH" ]; then
        cp "$DB_PATH" "$DB_PATH.before-seed"
    fi
    cp seed/seed.db "$DB_PATH"
    touch /data/.seeded
    echo "Seeded database from seed/seed.db"
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput
exec "$@"
