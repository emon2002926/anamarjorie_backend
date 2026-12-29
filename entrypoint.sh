#!/bin/sh
set -e

# When an update is going to change the database, a copy of it is kept next to it first.
if [ -f "$DB_PATH" ] && ! python manage.py migrate --check > /dev/null 2>&1; then
    python -c 'import sqlite3, sys; sqlite3.connect(sys.argv[1]).backup(sqlite3.connect(sys.argv[2]))' \
        "$DB_PATH" "$DB_PATH.before-$(date +%Y%m%d-%H%M%S)"
fi
python manage.py migrate --noinput
python manage.py collectstatic --noinput
# Process existing uploads one after the other without delaying web server startup.
# Finished photos are skipped on later deploys.
(
    python manage.py clean_photos || true
    python manage.py measure_files || true
    if [ "${OPTIMIZED_IMAGES:-true}" = "true" ]; then
        python manage.py optimize_images
    fi
) &
exec "$@"
