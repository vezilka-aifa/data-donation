import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse

logger = logging.getLogger(__name__)


def health_check(_request):
    """Liveness + DB-readiness probe.

    #136 - used to always return 200, so the docker HEALTHCHECK +
    `depends_on: service_healthy` chain would mark the backend healthy
    even mid-Postgres outage and traffic would keep flowing through
    nginx → backend → exception. Now we pop a one-shot `SELECT 1`
    against the default connection. On failure we 503 + log; the
    docker probe sees red, nginx (#198 wires `depends_on:
    backend: service_healthy` for celery) holds its dependents, and an
    operator gets the signal in the logs.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError as exc:
        logger.warning("health_check db ping failed: %s", exc)
        return JsonResponse(
            {"status": "degraded", "db": "unreachable"},
            status=503,
        )
    return JsonResponse({"status": "ok"})
