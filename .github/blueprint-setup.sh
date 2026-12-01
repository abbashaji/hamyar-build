#!/usr/bin/env bash
# Project setup for the acceptance jobs. Runs inside the work checkout (the cell's code) with the TRUSTED copy of
# this script. Installs dependencies once a package manifest exists; before that there is nothing to install.
# The stack is recorded in docs/adr/stack-and-host.md (PB-2); extend this script when that record needs more
# (for example a database service for integration tests). No secrets are available here, by design.
set -euo pipefail
if [ -f package-lock.json ]; then
  npm ci --no-audit --no-fund
elif [ -f package.json ]; then
  npm install --no-audit --no-fund
fi
