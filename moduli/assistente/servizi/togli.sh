#!/usr/bin/env bash
# Rimuove il connettore per Claude: lo lancia il motore quando il modulo si disinstalla. Rimuove servizi, collegamento al
# login unico, cartelle e utente di sistema. Tutti i collegamenti di Claude smettono di funzionare.
set -uo pipefail
: "${TAKIT_IMPIANTO:?manca TAKIT_IMPIANTO: questo file lo lancia il motore}"
: "${TAKIT_RADICE:?}"
QUI="$(cd "$(dirname "$0")" && pwd)"
SYSTEMD="${TAKIT_PROVA_SYSTEMD:-/etc/systemd/system}"
LAVORO="$(python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1] + "/strumenti"); import impianto; print(impianto.leggi_impianto(sys.argv[2]).lavoro)' "$TAKIT_RADICE" "$TAKIT_IMPIANTO")" || {
  echo "ERRORE: impossibile leggere il file dell'impianto."; exit 1; }
echo "== Servizi di sistema"
if [ -z "${TAKIT_PROVA_SYSTEMD:-}" ]; then
  systemctl disable --now takit-assistente.service takit-assistente-richieste.path 2>/dev/null || true
fi
rm -f "$SYSTEMD/takit-assistente.service" "$SYSTEMD/takit-assistente-richieste.path" "$SYSTEMD/takit-assistente-richieste.service"
[ -z "${TAKIT_PROVA_SYSTEMD:-}" ] && systemctl daemon-reload
echo "  ✔ servizi rimossi"
echo "== Login unico"
python3 -I "$QUI/login.py" scollega --impianto "$TAKIT_IMPIANTO" || exit 1
echo "== Cartelle e utente"
rm -rf "$LAVORO/assistente"
[ -z "${TAKIT_PROVA_SYSTEMD:-}" ] && rm -rf /var/lib/takit-assistente
if [ -z "${TAKIT_PROVA_SYSTEMD:-}" ] && id takit-assistente >/dev/null 2>&1; then
  userdel takit-assistente 2>/dev/null || echo "  ! utente takit-assistente non rimosso"
fi
echo "  ✔ registrazioni, gettoni e registro del connettore rimossi"
