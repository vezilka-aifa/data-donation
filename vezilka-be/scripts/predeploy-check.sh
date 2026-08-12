#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE_DIR="$(cd "${BACKEND_DIR}/.." && pwd)"
# Monorepo layout: <workspace>/{vezilka-be,vezilka-fe}. The default was a
# legacy split-repo path (vezilka-data-donations-frontend) that no longer
# exists.
FRONTEND_DIR="${FRONTEND_DIR:-${WORKSPACE_DIR}/vezilka-fe}"
PYTHON_BIN="${PYTHON_BIN:-${BACKEND_DIR}/venv/bin/python}"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="${PYTHON_BIN_FALLBACK:-python}"
fi

run_step() {
  printf "\n==> %s\n" "$1"
  shift
  "$@"
}

run_backend_deploy_check() {
  env \
    DJANGO_ENV=production \
    SECRET_KEY="${DEPLOY_CHECK_SECRET_KEY:-prod-check-secret-with-enough-entropy-for-django-deploy-check-2026}" \
    DEBUG=False \
    ALLOWED_HOSTS="${DEPLOY_CHECK_ALLOWED_HOSTS:-example.com}" \
    CORS_ALLOWED_ORIGINS="${DEPLOY_CHECK_CORS_ALLOWED_ORIGINS:-https://example.com}" \
    CSRF_TRUSTED_ORIGINS="${DEPLOY_CHECK_CSRF_TRUSTED_ORIGINS:-https://example.com}" \
    SESSION_COOKIE_SECURE=True \
    CSRF_COOKIE_SECURE=True \
    SECURE_SSL_REDIRECT=True \
    EMAIL_BACKEND="${DEPLOY_CHECK_EMAIL_BACKEND:-django.core.mail.backends.smtp.EmailBackend}" \
    DB_NAME="${DEPLOY_CHECK_DB_NAME:-vezilka}" \
    DB_USER="${DEPLOY_CHECK_DB_USER:-vezilka}" \
    DB_PASSWORD="${DEPLOY_CHECK_DB_PASSWORD:-vezilka}" \
    DB_HOST="${DEPLOY_CHECK_DB_HOST:-localhost}" \
    DB_PORT="${DEPLOY_CHECK_DB_PORT:-5432}" \
    "${PYTHON_BIN}" manage.py check --deploy
}

cd "${BACKEND_DIR}"
run_step "Backend whitespace check" git diff --check
run_step "Backend settings tests" "${PYTHON_BIN}" tests/test_settings_config.py
run_step "Backend Django tests" "${PYTHON_BIN}" manage.py test
run_step "Backend Django deploy check" run_backend_deploy_check
run_step "Backend Python dependency check" "${PYTHON_BIN}" -m pip check

if [[ -d "${FRONTEND_DIR}" ]]; then
  cd "${FRONTEND_DIR}"
  run_step "Frontend whitespace check" git diff --check

  if [[ "${RUN_NPM_AUDIT:-1}" == "1" ]]; then
    run_step "Frontend npm audit" npm audit --audit-level=moderate
  else
    printf "\n==> Frontend npm audit skipped because RUN_NPM_AUDIT=%s\n" "${RUN_NPM_AUDIT}"
  fi

  run_step "Frontend lint" npm run lint
  run_step "Frontend production build" env \
    NEXT_PUBLIC_API_URL="${NEXT_PUBLIC_API_URL:-http://localhost:8000}" \
    NEXT_TELEMETRY_DISABLED=1 \
    npm run build -- --debug
else
  printf "\n==> Frontend checks skipped; FRONTEND_DIR does not exist: %s\n" "${FRONTEND_DIR}"
fi

printf "\nAll pre-deploy checks passed.\n"
