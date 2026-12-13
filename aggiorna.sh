#!/usr/bin/env bash
# Porta lo stack di questo server all'ultima versione pubblicata. È il comando da lanciare nel terminale
# quando c'è una versione nuova:
#   sudo bash /opt/takit-stack/aggiorna.sh
#
# Scarica la versione nuova, rimette a posto i servizi di sistema dello stack (console, sorveglianza, copie,
# giro di ogni notte) e riavvia la console. Non tocca i moduli installati, i dati, i segreti, il file
# dell'impianto, la password del secondo accesso. Quello che cambia nei moduli lo applica poi la console da sola,
# appena ripartita: rifà "Aggiorna l'installazione" dei moduli cambiati (dalla alfa.39). Si può rilanciare senza danni.
set -euo pipefail

QUI=$(cd "$(dirname "$0")" && pwd)
# Chi lancia questo file dalla console parte dalla cartella di un modulo, e una versione nuova puo' toglierla
# (il 19/11/2026 "console" e' diventato "sistema"): ci si mette in una cartella che resta.
cd "$QUI"
ETC=/etc/takit-stack
IMPIANTO=$ETC/impianto.json

dici()   { printf '%s\n' "$*"; }
fatto()  { printf '  ✔ %s\n' "$*"; }
errore() { printf 'ERRORE: %s\n' "$*" >&2; exit 1; }

umask 022
[ "$(id -u)" -eq 0 ] || errore "va eseguito come amministratore: sudo bash $0"
[ -f "$IMPIANTO" ] || errore "su questo server lo stack non è installato: eseguire prima installa.sh"

if [ "${1:-}" != "--seconda-parte" ]; then
  dici "== Nuova versione"
  prima=$(git -C "$QUI" rev-parse --short HEAD)
  git -C "$QUI" pull --ff-only --quiet \
    || errore "impossibile scaricare la nuova versione. Se in $QUI sono stati modificati dei file a mano, il motivo è quello."
  dopo=$(git -C "$QUI" rev-parse --short HEAD)
  if [ "$prima" = "$dopo" ]; then fatto "già all'ultima versione ($dopo)"; else fatto "da $prima a $dopo"; fi
  # questo file può essere appena cambiato: il resto lo fa la versione nuova, letta da capo
  exec bash "$QUI/aggiorna.sh" --seconda-parte
fi

dici "== Servizi di sistema"
python3 "$QUI/strumenti/motore.py" sistema --impianto "$IMPIANTO" >/dev/null \
  || errore "il motore non riesce a scrivere i servizi: le schede di questa versione contengono un errore. La console resta quella precedente."
install -m 0644 "$ETC"/motore/systemd/takit-*.service "$ETC"/motore/systemd/takit-*.timer \
  "$ETC"/motore/systemd/takit-*.path /etc/systemd/system/
systemctl daemon-reload
# shellcheck disable=SC2046
systemctl enable --now $(cat "$ETC/motore/systemd/da-accendere.txt") >/dev/null
fatto "servizi di sistema installati"
systemctl restart takit-console.service
fatto "console riavviata"
# Chi lavora per la console riparte con il codice nuovo: vede che lo stack e' cambiato e rifa' da solo l'installazione
# dei moduli cambiati, poi il controllo degli aggiornamenti. Dalla console sta gia' lavorando (questo file lo lancia
# lui) e la richiesta non cambia niente; dal terminale lo fa partire adesso, invece che alla prossima richiesta.
systemctl start --no-block takit-console-lavori.service 2>/dev/null || true

dici ""
dici "Completato. Se questa versione modifica un modulo installato, la console ne ripete automaticamente l'installazione subito dopo."
