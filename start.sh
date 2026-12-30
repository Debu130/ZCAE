#!/usr/bin/env bash
# Zero-Cost AI Executive — Quick-Start Launcher
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="${ROOT_DIR}/backend"
FRONTEND_DIR="${ROOT_DIR}/frontend"
SIDECAR_DIR="${ROOT_DIR}/sidecar-whatsapp"

BACKEND_HOST="${APP_HOST:-127.0.0.1}"
BACKEND_PORT="${APP_PORT:-8000}"
FRONTEND_HOST="${FRONTEND_HOST:-127.0.0.1}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
SIDECAR_HOST="${WA_SIDECAR_HOST:-127.0.0.1}"
SIDECAR_PORT="${WA_SIDECAR_PORT:-3001}"

MODE="all"
WITH_SIDECAR=0
CHECK_ONLY=0

usage() {
  cat <<EOF
Usage: ./start.sh [OPTIONS]

Options:
  --backend-only    Start only the FastAPI backend (${BACKEND_HOST}:${BACKEND_PORT})
  --frontend-only   Start only the Vite React dashboard (${FRONTEND_HOST}:${FRONTEND_PORT})
  --with-sidecar    Also start the optional Baileys WhatsApp Web sidecar (${SIDECAR_HOST}:${SIDECAR_PORT})
  --check           Check prerequisites and exit without starting services
  -h, --help        Show this help message

Examples:
  ./start.sh --check
  ./start.sh
  ./start.sh --backend-only
  ./start.sh --with-sidecar
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backend-only)
      MODE="backend"
      shift
      ;;
    --frontend-only)
      MODE="frontend"
      shift
      ;;
    --with-sidecar)
      WITH_SIDECAR=1
      shift
      ;;
    --check)
      CHECK_ONLY=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

REQUIRED_FAIL=0

log_ok()   { printf "  [OK]   %s\n" "$1"; }
log_warn() { printf "  [WARN] %s\n" "$1"; }
log_miss() { printf "  [MISS] %s\n" "$1"; }

check_prerequisites() {
  echo "Checking prerequisites..."

  # Python / backend virtualenv
  if [[ -x "${BACKEND_DIR}/.venv/bin/python" ]]; then
    PY_VER="$("${BACKEND_DIR}/.venv/bin/python" --version 2>&1)"
    log_ok "backend/.venv (${PY_VER})"
  elif command -v python3 >/dev/null 2>&1; then
    PY_VER="$(python3 --version 2>&1)"
    log_warn "python3 found (${PY_VER}), but backend/.venv is missing (run: cd backend && uv venv .venv && uv pip install -r requirements.txt)"
    if [[ "${MODE}" != "frontend" ]]; then
      REQUIRED_FAIL=1
    fi
  else
    log_miss "python3 not found"
    if [[ "${MODE}" != "frontend" ]]; then
      REQUIRED_FAIL=1
    fi
  fi

  if [[ "${MODE}" != "frontend" ]]; then
    if [[ -x "${BACKEND_DIR}/.venv/bin/uvicorn" ]]; then
      log_ok "backend/.venv/bin/uvicorn"
    else
      log_miss "backend/.venv/bin/uvicorn not found (install backend/requirements.txt)"
      REQUIRED_FAIL=1
    fi
  fi

  # Node / npm
  if command -v node >/dev/null 2>&1; then
    log_ok "node ($(node --version))"
  else
    log_miss "node not found (Node.js >= 20 required for frontend/sidecar)"
    if [[ "${MODE}" != "backend" || "${WITH_SIDECAR}" -eq 1 ]]; then
      REQUIRED_FAIL=1
    fi
  fi

  if command -v npm >/dev/null 2>&1; then
    log_ok "npm ($(npm --version))"
  else
    log_miss "npm not found"
    if [[ "${MODE}" != "backend" || "${WITH_SIDECAR}" -eq 1 ]]; then
      REQUIRED_FAIL=1
    fi
  fi

  if [[ "${MODE}" != "backend" ]]; then
    if [[ -d "${FRONTEND_DIR}/node_modules" ]]; then
      log_ok "frontend/node_modules"
    else
      log_miss "frontend/node_modules missing (run: cd frontend && npm install)"
      REQUIRED_FAIL=1
    fi
  fi

  if [[ "${WITH_SIDECAR}" -eq 1 ]]; then
    if [[ -d "${SIDECAR_DIR}/node_modules" ]]; then
      log_ok "sidecar-whatsapp/node_modules"
    else
      log_miss "sidecar-whatsapp/node_modules missing (run: cd sidecar-whatsapp && npm install)"
      REQUIRED_FAIL=1
    fi
  fi

  # Optional external binaries (never fail check)
  if command -v ollama >/dev/null 2>&1; then
    log_ok "ollama (optional local LLM) found"
  else
    log_warn "ollama not installed (optional — AI Hub auto-falls back to free-tier APIs or manual handoff)"
  fi

  if command -v tesseract >/dev/null 2>&1; then
    log_ok "tesseract (optional OCR for scanned PDFs) found"
  else
    log_warn "tesseract not installed (optional — digital/table PDFs work without OCR)"
  fi
}

check_prerequisites

if [[ "${CHECK_ONLY}" -eq 1 ]]; then
  if [[ "${REQUIRED_FAIL}" -ne 0 ]]; then
    echo ""
    echo "One or more required prerequisites are missing." >&2
    exit 1
  fi
  echo ""
  echo "All required prerequisites are ready."
  exit 0
fi

if [[ "${REQUIRED_FAIL}" -ne 0 ]]; then
  echo ""
  echo "Aborting: install the missing required prerequisites above first." >&2
  exit 1
fi

PIDS=()

cleanup() {
  local exit_code=$?
  if [[ "${#PIDS[@]}" -gt 0 ]]; then
    echo ""
    echo "Shutting down Zero-Cost AI Executive..."
    for pid in "${PIDS[@]}"; do
      if kill -0 "${pid}" >/dev/null 2>&1; then
        kill -TERM "${pid}" >/dev/null 2>&1 || true
      fi
    done
    for pid in "${PIDS[@]}"; do
      wait "${pid}" >/dev/null 2>&1 || true
    done
  fi
  exit "${exit_code}"
}

trap cleanup INT TERM EXIT

start_backend() {
  echo "Starting Backend (FastAPI) at http://${BACKEND_HOST}:${BACKEND_PORT} ..."
  (
    cd "${BACKEND_DIR}"
    exec .venv/bin/uvicorn app.main:app --host "${BACKEND_HOST}" --port "${BACKEND_PORT}"
  ) &
  PIDS+=("$!")
}

start_frontend() {
  echo "Starting Frontend (Vite) at http://${FRONTEND_HOST}:${FRONTEND_PORT} ..."
  (
    cd "${FRONTEND_DIR}"
    exec npm run dev -- --host "${FRONTEND_HOST}" --port "${FRONTEND_PORT}"
  ) &
  PIDS+=("$!")
}

start_sidecar() {
  echo "Starting Optional Baileys Sidecar at http://${SIDECAR_HOST}:${SIDECAR_PORT} ..."
  echo "  NOTE: Unofficial WhatsApp Web bridge carries account-ban risk and defaults to WA_SIDECAR_ENABLED=false."
  (
    cd "${SIDECAR_DIR}"
    exec npm start
  ) &
  PIDS+=("$!")
}

echo ""
if [[ "${MODE}" == "all" || "${MODE}" == "backend" ]]; then
  start_backend
fi

if [[ "${MODE}" == "all" || "${MODE}" == "frontend" ]]; then
  start_frontend
fi

if [[ "${WITH_SIDECAR}" -eq 1 ]]; then
  start_sidecar
fi

echo ""
echo "Zero-Cost AI Executive is starting. Press Ctrl+C to stop all services."
echo "-----------------------------------------------------------------------"
if [[ "${MODE}" == "all" || "${MODE}" == "frontend" ]]; then
  echo "  Dashboard : http://${FRONTEND_HOST}:${FRONTEND_PORT}"
fi
if [[ "${MODE}" == "all" || "${MODE}" == "backend" ]]; then
  echo "  API Docs  : http://${BACKEND_HOST}:${BACKEND_PORT}/docs"
  echo "  Health    : http://${BACKEND_HOST}:${BACKEND_PORT}/api/health"
fi
if [[ "${WITH_SIDECAR}" -eq 1 ]]; then
  echo "  WA Sidecar: http://${SIDECAR_HOST}:${SIDECAR_PORT}/health"
fi
echo "-----------------------------------------------------------------------"

wait
