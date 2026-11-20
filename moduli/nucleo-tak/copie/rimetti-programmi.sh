#!/usr/bin/env bash
# Rimette il registro dei programmi che hanno un certificato del TAK Server. Lo lancia il ripristino dei backup con il
# TAK Server spento. Se il backup dice che non c'era nessun programma, il registro torna vuoto.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}" "${TAKIT_DATI:?}"
P="$TAKIT_DATI/nucleo-tak/programmi"
umask 077
rm -rf "$P.rimesso" "$P.prima"
if [ -f "$TAKIT_COPIA_CARTELLA/programmi.tar" ]; then
  if ! mkdir -p "$P.rimesso" || ! tar -C "$P.rimesso" -xpf "$TAKIT_COPIA_CARTELLA/programmi.tar"; then
    rm -rf "$P.rimesso"
    echo "ERRORE: il registro dei programmi del backup non si apre: è rimasto quello di prima"
    exit 1
  fi
elif [ ! -e "$TAKIT_COPIA_CARTELLA/nessun-programma" ]; then
  echo "ERRORE: nel backup manca il registro dei programmi: è rimasto quello di prima"
  exit 1
fi
[ -e "$P" ] && mv "$P" "$P.prima"
if [ -d "$P.rimesso" ]; then
  mv "$P.rimesso" "$P"
  echo "✔ registro dei programmi rimesso: $(find "$P" -mindepth 1 -maxdepth 1 -type f ! -name '*.tolto' | wc -l) programmi"
else
  echo "✔ nel backup non c'era nessun programma con un certificato"
fi
rm -rf "$P.prima"
