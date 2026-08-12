import os
from celery import Celery
from kombu import Queue


os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vezilka_data_donations.settings")

app = Celery("vezilka_data_donations")

app.config_from_object("django.conf:settings", namespace="CELERY")

# Two-queue topology so a 25-minute OCR job can't head-of-line block a
# 200ms password-reset email. The compose split runs one celery worker
# per queue:
#   - `ocr`     → high-RAM/CPU box, --concurrency=10, runs only OCR tasks
#   - `default` → small worker, --concurrency=4, runs emails + everything else
# Tasks not listed in task_routes land in `default` via task_default_queue.
app.conf.task_default_queue = "default"
app.conf.task_queues = (
    Queue("default"),
    Queue("ocr"),
)
app.conf.task_routes = {
    "donations.tasks.prepare_ocr_submission": {"queue": "ocr"},
    "donations.tasks.ocr_page_batch": {"queue": "ocr"},
    "donations.tasks.finalize_ocr_submission": {"queue": "ocr"},
    "donations.tasks.prepare_scanned_text_document": {"queue": "ocr"},
}

# Enable Celery's priority feature on the Redis broker. Celery emulates
# priority on Redis by maintaining N parallel sublists per queue (one
# per priority step) and pulling from the highest first. With these
# steps, apply_async(priority=9) jumps the queue over priority=5 work
# that arrived earlier. Used by the OCR scheduler: a new submission's
# first batch (3 pages) is enqueued at priority=9 so it gets a fast
# first impression even when 10 workers are pinned by large jobs;
# subsequent batches (10 pages) drop to priority=5 and round-robin
# fairly with everyone else.
app.conf.broker_transport_options = {
    "priority_steps": list(range(10)),
    "queue_order_strategy": "priority",
}

# Beat-scheduled tasks. The celery-beat container runs `celery -A
# vezilka_data_donations beat` and emits these into the broker on the
# cadence below; the worker pool picks them up via the default queue
# routing above.
app.conf.beat_schedule = {
    "mark-stale-ocr-processing-failed": {
        "task": "donations.tasks.mark_stale_processing_failed",
        "schedule": 300.0,
    },
    "cleanup-ocr-intermediates": {
        "task": "donations.tasks.cleanup_ocr_intermediates",
        "schedule": 24 * 60 * 60.0,
    },
    "expire-stale-scanned-text-claims": {
        "task": "donations.tasks.expire_stale_scanned_text_claims",
        # Short cadence (5 min) so a hoarded claim is back in the pool
        # quickly after its TTL elapses.
        "schedule": 300.0,
    },
}

app.autodiscover_tasks()
