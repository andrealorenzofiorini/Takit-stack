#!/usr/bin/env bash
# Fa ripartire il TAK Server e aspetta che rispondano la porta 8089 e, dalla alfa.30, la parte web (8443). Il database
# resta acceso, a meno che sia lui a non rispondere (dalla alfa.52): il suo contenitore parte con uno script che lancia
# PostgreSQL e resta acceso anche se PostgreSQL non parte. Laboratorio, 26/11/2026: contenitore "acceso" con nessuno
# dentro, e far ripartire il solo TAK Server non poteva servire. Allora riparte prima il database. "Risponde" lo dice servizi/risponde.py: la porta di un contenitore acceso si apre sul
# server anche quando dentro nessuno ascolta.
# E' il rimedio al controllo in piu' del TAK Server (servizi/guardia.sh): un programma interno fermo, o che ha
# finito la sua memoria. Lo preme l'amministratore, e lo stack da solo quando quel controllo non va da due giri
# di sorveglianza (scheda, "controllo.rimedio"), mai piu' di tre volte in un giorno.
# I telefoni si scollegano e rientrano da soli quando il TAK Server e' di nuovo pronto (due-cinque minuti).
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}"
D=${TAKIT_DOCKER:-docker}
SERVER=${TAKIT_GUARDIA_SERVER:-takit-nucleo-tak-server-1}
DB=${TAKIT_GUARDIA_DB:-takit-nucleo-tak-db-1}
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
pronto() { "$D" exec "$DB" pg_isready -U postgres -q >/dev/null 2>&1; }
# PostgreSQL e' acceso dentro il contenitore? (acceso ma non pronto = si sta avviando o sta rileggendo il suo diario)
dentro() { "$D" top "$DB" -eo args 2>/dev/null | grep -q -E '(^|/)(postgres|postmaster)( |:|$)'; }
aspetta_il_database() {
  for _ in $(seq 1 "${TAKIT_ATTESA_DATABASE_TAK:-90}"); do
    if pronto; then return 0; fi
    sleep 2
  done
  return 1
}
database=""
if ! pronto; then
  database=no
  if dentro; then
    # non si tocca un PostgreSQL che sta partendo: fermarlo adesso vorrebbe dire ricominciare da capo
    echo "  il database si sta avviando: attesa dei primi collegamenti accettati..."
    aspetta_il_database && database=avviato
  else
    # Laboratorio, 26/11/2026 (alfa.53). Il contenitore del database non passa a PostgreSQL il segnale di arresto: ogni
    # arresto finisce di forza e lascia i file che dicono "sono acceso" (postmaster.pid nella cartella dei dati,
    # .s.PGSQL.5432.lock accanto alla presa). Alla partenza dopo, PostgreSQL li ignora se il numero scritto dentro e'
    # il suo o di nessuno; se e' quello di un altro programma acceso in quel momento (i numeri ricominciano da capo a
    # ogni avvio del contenitore) crede di essere gia' acceso e si chiude: "pg_ctl: could not start server". Lo
    # script del contenitore non riprova. Qui PostgreSQL non e' acceso, quindi quei file sono di sicuro vecchi.
    echo "  nel contenitore del database PostgreSQL non e' acceso: rimozione dei residui dell'ultimo arresto"
    echo "  e riavvio del contenitore..."
    "$D" exec "$DB" sh -c 'rm -f /run/postgresql/.s.PGSQL.*.lock /var/run/postgresql/.s.PGSQL.*.lock /tmp/.s.PGSQL.*.lock
                           [ -n "${PGDATA:-}" ] && rm -f "$PGDATA/postmaster.pid"; :' >/dev/null 2>&1
    "$D" restart -t 20 "$DB" >/dev/null 2>&1
    aspetta_il_database && database=si
  fi
  if [ "$database" = no ]; then
    echo
    echo "== In breve"
    if dentro; then
      echo "ERRORE: il database del TAK Server e' acceso ma non accetta ancora collegamenti (forse sta rileggendo il suo diario)."
      echo "  Il TAK Server non e' stato modificato. Riprovare tra qualche minuto; se la situazione non cambia, preparare un rapporto per l'assistenza."
    else
      echo "ERRORE: il database del TAK Server non accetta collegamenti nemmeno dopo il riavvio."
      echo "  Il TAK Server senza database non si avvia: non e' stato modificato. Preparare un rapporto per l'assistenza (pagina Sistema)"
      echo "  e inviarlo ai manutentori dello stack: contiene il registro del database."
    fi
    exit 1
  fi
  echo "  ✔ il database risponde di nuovo"
fi
echo "  riavvio del TAK Server: i telefoni si scollegano e si ricollegano automaticamente..."
"$D" restart -t 60 "$SERVER" >/dev/null 2>&1
codice=$?
# quello che c'era nei registri fino a qui e' gia' stato visto: il prossimo controllo guarda solo le righe nuove
mkdir -p "$SEGNI" 2>/dev/null
for p in messaging api; do
  [ -f "$REGISTRI/takserver-$p.log" ] && stat -c %s "$REGISTRI/takserver-$p.log" > "$SEGNI/$p.letto" 2>/dev/null
done
passati=0; porta=""; web=""; motivo=""
if [ "$codice" -eq 0 ]; then
  echo "  attesa della risposta della porta 8089 (di solito due-cinque minuti)..."
  while [ "$passati" -lt "$ATTESA" ]; do
    if python3 "$RISPONDE" tcp "${TAKIT_PORTA_DISPOSITIVI:-8089}" 2>/dev/null; then porta=si; break; fi
    sleep 5; passati=$(( passati + 5 ))
  done
  # poi la parte web: quella dei telefoni puo' partire anche quando lei no
  if [ -n "$porta" ]; then
    echo "  attesa della risposta della parte web (porta 8443)..."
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
echo "✔ TAK Server riavviato: la porta 8089 e la parte web rispondono dopo circa $passati secondi."
[ "$database" = si ] && echo "! Il database non era acceso: è stato riavviato anche il database. Se si ripete, inviare un rapporto per l'assistenza."
exit 0
