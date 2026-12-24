FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x entrypoint.sh && mkdir -p /data/media

ENV DB_PATH=/data/db.sqlite3 MEDIA_ROOT=/data/media
VOLUME /data
EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
# Threads: without them a video that uploads for longer than the timeout is cut
# off, and three slow uploads keep everyone else waiting.
CMD ["gunicorn", "core.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "4", "--timeout", "120"]
