# CppQuest — production image.
#
# Design notes:
#  * Runs as a non-root user. A container escape should not start from uid 0.
#  * Exactly ONE uvicorn worker. The rate limiter is in-process memory, so a
#    second worker would silently double every limit. Scale by putting a shared
#    store behind security.limiter first, not by adding workers.
#  * No volume. State lives in PostgreSQL via DATABASE_URL, because the target
#    host has no persistent disk. Deploy without DATABASE_URL and the app falls
#    back to SQLite inside the container — which every redeploy destroys.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CPPQUEST_ENV=production

WORKDIR /app

# Dependencies first so code edits don't invalidate the wheel cache layer.
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
 && python -m pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY frontend/ ./frontend/

# Unprivileged runtime user.
RUN useradd --create-home --shell /usr/sbin/nologin cppquest \
 && chown -R cppquest:cppquest /app
USER cppquest

EXPOSE 8000

# --proxy-headers + --forwarded-allow-ips make client_ip() read the real client
# from X-Forwarded-For instead of bucketing every user under the router's IP.
# Only correct because the container is reachable solely through the platform
# router; exposing it directly would let clients spoof their own IP.
CMD ["sh", "-c", "exec uvicorn backend.app:app \
  --host 0.0.0.0 --port ${PORT:-8000} \
  --workers 1 \
  --proxy-headers --forwarded-allow-ips='*' \
  --timeout-keep-alive 15 \
  --h11-max-incomplete-event-size 16384 \
  --no-server-header \
  --log-level warning"]
