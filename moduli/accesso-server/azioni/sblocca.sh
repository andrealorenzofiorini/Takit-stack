#!/usr/bin/env bash
# Toglie tutti i blocchi del blocco dei tentativi: per chi ha bloccato se stesso sbagliando la password.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" sblocca
