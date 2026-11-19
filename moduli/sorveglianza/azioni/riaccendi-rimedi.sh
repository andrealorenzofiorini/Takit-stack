#!/usr/bin/env bash
# Riaccende i rimedi che la sorveglianza preme da sola.
# E' l'interruttore di sicurezza della guardia: se un rimedio automatico fa piu' danno che bene, si spegne da qui
# senza toccare nient'altro. Finche' e' spento il Riepilogo lo ricorda.
set -uo pipefail
: "${TAKIT_IMPIANTO:?questo file va lanciato dalla console, su un server che ha il suo file impianto}"
exec python3 "$TAKIT_RADICE/strumenti/salute.py" riaccendi-rimedi --impianto "$TAKIT_IMPIANTO"
