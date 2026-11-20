#!/usr/bin/env bash
# Il controllo in piu' del TAK Server (scheda, "controllo.in_piu"): la porta 8089 puo' rispondere mentre dentro
# qualcosa non va. Lo lancia la sorveglianza ogni cinque minuti, solo se la 8089 risponde. Guarda tre cose:
#   1. il database accetta collegamenti;
#   2. i tre programmi del TAK Server (config, messaging, api) sono accesi: se "api" muore la 8089 resta aperta,
#      ma arruolamento, pagina di amministrazione e portale smettono di funzionare;
#   3. dall'ultimo controllo riuscito nessuno dei due programmi principali ha finito la sua memoria
#      ("OutOfMemoryError: Java heap space"): dopo quell'errore il programma resta acceso ma non lavora piu' bene;
#   4. (dalla alfa.30) la parte web risponde davvero sulla 8443: il 20/11/2026 il programma "api" era acceso ma la sua
#      applicazione non era partita, e la porta si apriva lo stesso (la tiene aperta Docker).
# Esce con 0 se va tutto bene; l'ultima riga dice com'e' andata. Non cambia nulla sul TAK Server: il rimedio e' un
# altro file (azioni/riparti.sh) e lo preme la guardia della console, con le sue protezioni.
# Nei primi dieci minuti dopo un'accensione non giudica: il TAK Server ci mette alcuni minuti a partire, e
# farlo ripartire mentre parte e' il modo sicuro per non farlo partire mai.
#
# Casi e soglie dal "Guard Dog" di infra-TAK 10.4.1-alpha (scripts/guarddog/tak-process-watch.sh, tak-oom-watch.sh,
# tak-db-watch.sh; Copyright (C) 2026 Andreas Johansson, TAKWERX; AGPL-3.0-or-later), riscritti il 19/11/2026 per
# un TAK Server che gira in un contenitore. Diverso da li': l'errore di memoria si cerca solo nelle righe scritte
# dopo l'ultimo controllo riuscito, cosi' un errore vecchio non fa ripartire il TAK Server una seconda volta.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la sorveglianza}"
D=${TAKIT_DOCKER:-docker}
SERVER=${TAKIT_GUARDIA_SERVER:-takit-nucleo-tak-server-1}
DB=${TAKIT_GUARDIA_DB:-takit-nucleo-tak-db-1}
REGISTRI="$TAKIT_DATI/nucleo-tak/pacchetto-aperto/tak/logs"
SEGNI="$TAKIT_DATI/nucleo-tak/guardia"
AVVIO=${TAKIT_GUARDIA_AVVIO:-600}

partito=$("$D" inspect --format '{{.State.StartedAt}}' "$SERVER" 2>/dev/null) || { echo "il contenitore del TAK Server non c'e'"; exit 1; }
da=$(( $(date +%s) - $(date -d "$partito" +%s 2>/dev/null || echo 0) ))
if [ "$da" -ge 0 ] && [ "$da" -lt "$AVVIO" ]; then
  echo "TAK Server acceso da $(( da / 60 )) minuti: si sta ancora avviando, non lo giudico"
  exit 0
fi
if ! "$D" exec "$DB" pg_isready -U postgres -q >/dev/null 2>&1; then
  echo "il database del TAK Server non accetta collegamenti: il TAK Server non salva e non rilegge nulla"
  exit 1
fi
# Non riuscire a guardare non e' un guasto: se Docker non da' l'elenco dei programmi, o l'elenco non ne mostra
# nessuno dei tre mentre la porta 8089 risponde, vuol dire che qui i programmi si vedono in un altro modo. Allora
# non si giudica: un controllo sbagliato farebbe ripartire un TAK Server che funziona.
vede=si
processi=$("$D" top "$SERVER" -eo args 2>/dev/null) || vede=""
mancano=""; trovati=0
for p in config messaging api; do
  case "$processi" in *"spring.profiles.active=$p"*) trovati=$(( trovati + 1 )) ;; *) mancano="$mancano $p" ;; esac
done
[ "$trovati" -eq 0 ] && vede=""
if [ -n "$vede" ] && [ -n "$mancano" ]; then
  echo "nel TAK Server non sono accesi i programmi:$mancano. La porta 8089 risponde, ma una parte del TAK Server e' ferma"
  exit 1
fi
mkdir -p "$SEGNI" 2>/dev/null
for p in messaging api; do
  f="$REGISTRI/takserver-$p.log"
  [ -f "$f" ] || continue
  lungo=$(stat -c %s "$f" 2>/dev/null || echo 0)
  visto=$(cat "$SEGNI/$p.letto" 2>/dev/null || echo 0)
  case "$visto" in ''|*[!0-9]*) visto=0 ;; esac
  [ "$visto" -gt "$lungo" ] && visto=0          # il registro e' ricominciato da capo
  if tail -c "+$(( visto + 1 ))" "$f" 2>/dev/null | grep -q "OutOfMemoryError: Java heap space"; then
    echo "il programma \"$p\" del TAK Server ha finito la sua memoria (OutOfMemoryError): resta acceso ma non lavora piu' bene"
    exit 1
  fi
  echo "$lungo" > "$SEGNI/$p.letto" 2>/dev/null
done
QUI=$(cd "$(dirname "$0")" && pwd)
if ! motivo=$(python3 "$QUI/risponde.py" tls "${TAKIT_PORTA_DEL_SERVER:-8443}" "$REGISTRI/takserver-api.log" "$partito" 2>/dev/null); then
  echo "la parte web del TAK Server non risponde (porte 8443 e 8446: pagina di amministrazione, portale, arruolamento)${motivo:+: $motivo}"
  exit 1
fi
if [ -z "$vede" ]; then
  echo "database pronto, parte web che risponde, nessun errore di memoria; i programmi interni qui non si riescono a leggere e non li giudico"
  exit 0
fi
echo "database pronto, programmi accesi (config, messaging, api), parte web che risponde, nessun errore di memoria"
exit 0
