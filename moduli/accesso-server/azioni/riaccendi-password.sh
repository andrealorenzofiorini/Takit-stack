#!/usr/bin/env bash
# Riaccende l'accesso con la password: toglie il file della console da /etc/ssh/sshd_config.d.
set -uo pipefail
exec python3 "$(dirname "$0")/accesso.py" riaccendi
