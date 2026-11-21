#!/usr/bin/env bash
# Spegne il blocco dei tentativi: fail2ban resta installato, la prigione sshd no.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" spegni-blocco
