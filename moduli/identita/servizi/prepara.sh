#!/usr/bin/env bash
# Prima dell'accensione: mette nella cartella che Authentik legge i due file che lo stack gli fa applicare:
#   - l'elenco di utenti e gruppi (LDAP), da cui il TAK Server sa chi puo' entrare e in quali canali;
#   - l'utente di servizio e la chiave con cui il portale gestisce utenti e gruppi.
# Si puo' rilanciare.
set -euo pipefail
: "${TAKIT_MOTORE:?manca TAKIT_MOTORE: questo file lo lancia il motore}"
QUI=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$TAKIT_MOTORE/login"

metti() {   # che cosa e', file di partenza, nome nella cartella di Authentik
  local da="$QUI/$2" a="$TAKIT_MOTORE/login/$3"
  if cmp -s "$da" "$a"; then
    echo "  ✔ $1: il file per Authentik e' gia' a posto"
  else
    # Scritto sul posto, non sostituito: Authentik si accorge solo dei file creati o modificati.
    cat "$da" > "$a"
    chmod 644 "$a"
    echo "  ✔ $1: file per Authentik scritto, lo applica da solo"
  fi
}

echo "== File per Authentik"
metti "elenco di utenti e gruppi" elenco/takit-elenco.yaml takit-elenco.yaml
metti "chiave per il portale" gestione/takit-gestione.yaml takit-gestione.yaml
