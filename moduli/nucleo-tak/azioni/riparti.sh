#!/usr/bin/env bash
# Fa ripartire il TAK Server (solo lui: il database resta acceso) e aspetta che rispondano la porta 8089 e, dalla
# alfa.30, la parte web (8443). "Risponde" lo dice servizi/risponde.py: la porta di un contenitore acceso si apre sul
# server anche quando dentro nessuno ascolta.
# E' il rimedio al controllo in piu' del TAK Server (servizi/guardia.sh): un programma interno fermo, o che ha
# finito la sua memoria. Lo preme l'amministratore, e lo stack da solo quando quel controllo non va da due giri
# di sorveglianza (scheda, "controllo.rimedio"), mai piu' di tre volte in un giorno.
# I telefoni si scollegano e rientrano da soli quando il TAK Server e' di nuovo pronto (due-cinque minuti).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}"
D=${TAKIT_DOCKER:-docker}
SERVER=${TAKIT_GUARDIA_SERVER:-takit-nucleo-tak-server-1}
REGISTRI="$TAKIT_DATI/nucleo-tak/pacchetto-aperto/tak/logs"
SEGNI="$TAKIT_DATI/nucleo-tak/guardia"
ATTESA=${TAKIT_ATTESA_RIPARTENZA:-420}
RISPONDE="$(cd "$(dirname "$0")" && pwd)/../servizi/risponde.py"

echo "== TAK Server"
if ! "$D" inspect "$SERVER" >/dev/null 2>&1; then
  echo
  echo "== In breve"
  echo "ERRORE: il TAK Server non e' installato o il suo contenitore non c'e': prima va installato o riacceso dalla sua pagina."
  exit 1
fi
echo "  fermo e riaccendo il TAK Server: i telefoni si scollegano e rientrano da soli..."
"$D" restart -t 60 "$SERVER" >/dev/null 2>&1
codice=$?
# quello che c'era nei registri fino a qui e' gia' stato visto: il prossimo controllo guarda solo le righe nuove
mkdir -p "$SEGNI" 2>/dev/null
for p in messaging api; do
  [ -f "$REGISTRI/takserver-$p.log" ] && stat -c %s "$REGISTRI/takserver-$p.log" > "$SEGNI/$p.letto" 2>/dev/null
done
passati=0; porta=""; web=""; motivo=""
if [ "$codice" -eq 0 ]; then
  echo "  aspetto che la porta 8089 risponda (di solito due-cinque minuti)..."
  while [ "$passati" -lt "$ATTESA" ]; do
    if python3 "$RISPONDE" tcp "${TAKIT_PORTA_DISPOSITIVI:-8089}" 2>/dev/null; then porta=si; break; fi
    sleep 5; passati=$(( passati + 5 ))
  done
  # poi la parte web: quella dei telefoni puo' partire anche quando lei no
  if [ -n "$porta" ]; then
    echo "  aspetto che risponda anche la parte web (porta 8443)..."
    partito=$("$D" inspect -f '{{.State.StartedAt}}' "$SERVER" 2>/dev/null)
    while [ "$passati" -lt "$ATTESA" ]; do
      motivo=$(python3 "$RISPONDE" tls "${TAKIT_PORTA_DEL_SERVER:-8443}" "$REGISTRI/takserver-api.log" "$partito" 2>/dev/null)
      c=$?
      if [ "$c" -eq 0 ]; then web=si; break; fi
      if [ "$c" -eq 2 ]; then break; fi
      motivo=""
      sleep 5; passati=$(( passati + 5 ))
    done
  fi
fi
echo
echo "== In breve"
if [ "$codice" -ne 0 ]; then
  echo "ERRORE: Docker non e' riuscito a far ripartire il TAK Server. Dalla sua pagina: \"Manutenzione\", \"Mostra il registro\"."
  exit 1
fi
if [ -z "$porta" ]; then
  echo "ERRORE: il TAK Server e' ripartito ma dopo $(( ATTESA / 60 )) minuti la porta 8089 non risponde ancora."
  echo "  Dalla sua pagina: \"Manutenzione\", \"Mostra il registro\". Se resta cosi', prepara un rapporto per l'assistenza."
  exit 1
fi
if [ -z "$web" ]; then
  echo "ERRORE: il TAK Server e' ripartito e la porta 8089 risponde (i telefoni rientrano), ma la parte web no"
  echo "  (porte 8443 e 8446: pagina di amministrazione, portale, arruolamento)${motivo:+: $motivo}."
  echo "  Dalla sua pagina: \"Manutenzione\", \"Mostra il registro\". Se resta cosi', prepara un rapporto per l'assistenza."
  exit 1
fi
echo "✔ TAK Server ripartito: la porta 8089 e la parte web rispondono dopo circa $passati secondi."
exit 0
