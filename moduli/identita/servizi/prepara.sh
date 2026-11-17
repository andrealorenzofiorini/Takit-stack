#!/usr/bin/env bash
# Prima dell'accensione: mette nella cartella che Authentik legge il file dell'elenco di utenti e gruppi
# (LDAP), quello da cui il TAK Server sa chi puo' entrare e in quali canali. Si puo' rilanciare.
set -euo pipefail
: "${TAKIT_MOTORE:?manca TAKIT_MOTORE: questo file lo lancia il motore}"
QUI=$(cd "$(dirname "$0")" && pwd)
da="$QUI/elenco/takit-elenco.yaml"
a="$TAKIT_MOTORE/login/takit-elenco.yaml"

echo "== Elenco di utenti e gruppi"
mkdir -p "$TAKIT_MOTORE/login"
if cmp -s "$da" "$a"; then
  echo "  ✔ il file per Authentik e' gia' a posto"
else
  # Scritto sul posto, non sostituito: Authentik si accorge solo dei file creati o modificati.
  cat "$da" > "$a"
  chmod 644 "$a"
  echo "  ✔ file per Authentik scritto: lo applica da solo"
fi
