#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys


def main():
    """Run administrative tasks."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vezilka_data_donations.settings")
    # #144 - refuse `manage.py runserver` in production. The prod stack uses
    # gunicorn from the Dockerfile so this is belt-and-braces against an
    # operator SSH'ing into the container and bootstrapping `runserver` to
    # debug (which would skip the static-files / SSL-redirect / per-worker
    # tuning of gunicorn). DJANGO_ENV=production is the same flag the
    # settings prod-mode guard pivots on.
    if (
        len(sys.argv) > 1
        and sys.argv[1] == "runserver"
        and os.environ.get("DJANGO_ENV") == "production"
    ):
        raise SystemExit(
            "manage.py runserver is disabled in production (DJANGO_ENV=production). "
            "Use gunicorn (see Dockerfile CMD)."
        )
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
