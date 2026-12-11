#!/usr/bin/env bash
####################################################################################
# Licensed under the Apache License, Version 2.0
#
# Ensure Google Data Cloud tools (Gemini CLI Data Cloud extensions, Data Agent Kit
# plugin, and google-cloud-geminidataanalytics) are installed non-interactively at
# initial deploy time.
####################################################################################

set -euo pipefail

STRICT="false"
for arg in "$@"; do
  case "${arg}" in
    --strict) STRICT="true" ;;
  esac
done

export GIT_TERMINAL_PROMPT=0

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd -P)"

PY_BIN="${REPO_ROOT}/.venv/bin/python"
IN_VENV="true"
if [[ ! -x "${PY_BIN}" ]]; then
  PY_BIN="$(command -v python3 || true)"
  IN_VENV="false"
fi

FAILURES=0
echo "==> Checking Google Data Cloud tools..."

if [[ -n "${PY_BIN}" ]]; then
  if "${PY_BIN}" -c "import google.cloud.geminidataanalytics" 2>/dev/null; then
    echo "  ok | google-cloud-geminidataanalytics Python SDK is already installed"
  else
    echo "  installing google-cloud-geminidataanalytics Python SDK..."
    pip_flags=(--quiet)
    if [[ "${IN_VENV}" != "true" ]]; then
      pip_flags+=(--user)
    fi
    if "${PY_BIN}" -m pip install "${pip_flags[@]}" google-cloud-geminidataanalytics </dev/null; then
      echo "  ok | installed google-cloud-geminidataanalytics"
    else
      echo "  warn | could not install google-cloud-geminidataanalytics via pip (create .venv and run: pip install -e '.[agents]')" >&2
      FAILURES=$((FAILURES + 1))
    fi
  fi
fi

if command -v gemini >/dev/null 2>&1; then
  if gemini extensions list </dev/null 2>/dev/null | grep -qiE "bigquery-conversational-analytics|bigquery-data-analytics|data-agent-kit"; then
    echo "  ok | Gemini CLI Data Cloud extension is already installed"
  else
    echo "  installing Gemini CLI Data Cloud extension (bigquery-conversational-analytics)..."
    if gemini extensions install --consent https://github.com/gemini-cli-extensions/bigquery-conversational-analytics </dev/null; then
      echo "  ok | installed Gemini CLI Data Cloud extension"
    else
      echo "  warn | could not auto-install Gemini CLI Data Cloud extension" >&2
      FAILURES=$((FAILURES + 1))
    fi
  fi
fi

if command -v agy >/dev/null 2>&1; then
  if agy plugin list </dev/null 2>/dev/null | grep -qi "data-agent-kit"; then
    echo "  ok | Antigravity Data Agent Kit plugin is already installed"
  else
    echo "  installing Antigravity Data Agent Kit plugin..."
    if agy plugin install https://github.com/GoogleCloudPlatform/data-agent-kit-plugin </dev/null; then
      echo "  ok | installed Antigravity Data Agent Kit plugin"
    else
      echo "  warn | could not auto-install Antigravity Data Agent Kit plugin" >&2
      FAILURES=$((FAILURES + 1))
    fi
  fi
fi

if [[ "${STRICT}" == "true" && "${FAILURES}" -gt 0 ]]; then
  echo "Error: ${FAILURES} Google Data Cloud tool installation(s) failed." >&2
  exit 1
fi
