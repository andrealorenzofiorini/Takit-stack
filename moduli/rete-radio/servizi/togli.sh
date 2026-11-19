#!/usr/bin/env bash
# Toglie la rete radio dal server: lo lancia il motore quando il modulo si disinstalla. Prima mette da parte, in una
# copia che legge solo l'amministratore del server, quello che serve per non dover riapprovare i gateway (registro,
# chiavi, certificato e canale dei gateway nuovi, icone e dati degli impianti). Se la copia non riesce non toglie niente.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}"
PROGRAMMA=/opt/mesh2tak-rete/rete_meshtastic.py
if [ ! -f "$PROGRAMMA" ]; then
  echo "  ✔ la rete radio non c'e' su questo server: niente da togliere"
  exit 0
fi
umask 077
CARTELLA="$TAKIT_DATI/rete-radio/tolta"
mkdir -p "$CARTELLA" && chmod 700 "$TAKIT_DATI/rete-radio" "$CARTELLA"
COPIA="$CARTELLA/rete-$(date +%Y%m%d-%H%M%S).tar.gz"
echo "== Copia di quello che serve per rimetterla"
codice=0
tar -C / -czf "$COPIA" --ignore-failed-read --warning=no-file-changed --exclude=var/lib/mesh2tak-rete/servizio/terreno \
    --exclude=var/lib/mesh2tak-rete/servizio/luoghi --exclude=var/lib/mesh2tak-rete/servizio/tmp \
    etc/mesh2tak-rete var/lib/mesh2tak-rete/servizio 2>/dev/null || codice=$?
# 1 = un file e' cambiato mentre lo copiavo (il servizio della pagina e' ancora acceso): la copia c'e' lo stesso
if [ "$codice" -gt 1 ] || [ ! -s "$COPIA" ]; then
  rm -f "$COPIA"
  echo "ERRORE: non riesco a fare la copia della rete dei gateway: non tolgo niente. Riprova; se non va, guarda lo spazio sul disco."
  exit 1
fi
echo "  ✔ $COPIA (la legge solo l'amministratore del server)"
echo "== Tolgo la rete radio"
python3 -I "$PROGRAMMA" disinstalla --si || exit 1
echo "  I gateway restano accesi e continuano a portare le radio al TAK Server; per tornare in questa pagina, dopo"
echo "  aver reinstallato il modulo, vanno approvati di nuovo (sul Raspberry: sudo bash installa-ponte-meshtastic.sh --accesso-esterno)."
