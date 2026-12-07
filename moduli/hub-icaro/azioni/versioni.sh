#!/usr/bin/env bash
# Pulsante "Versioni di ICARO pubblicate": quali versioni il registro del gestore fa leggere, quale e' in uso e quali
# questo stack conosce. Ogni notte lo preme anche lo stack: scrive qualcosa solo per una versione nuova, per l'accesso
# che non va piu' o per il token che scade entro un mese, e una volta sola. Non cambia nulla dell'Hub.
set -uo pipefail
: "${TAKIT_DATI:?questo file va lanciato dalla console}" "${TAKIT_SEGRETI:?}"
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/../servizi/registro.py" versioni
