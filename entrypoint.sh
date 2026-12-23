#!/bin/sh
set -e

python manage.py migrate --noinput
python manage.py collectstatic --noinput
# Process existing uploads one after the other without delaying web server startup.
# Finished photos are skipped on later deploys.
(
    python manage.py clean_photos || true
    if [ "${OPTIMIZED_IMAGES:-true}" = "true" ]; then
        python manage.py optimize_images
    fi
) &
exec "$@"
