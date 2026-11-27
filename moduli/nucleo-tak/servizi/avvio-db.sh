#!/bin/bash
# Involucro dello stack attorno allo script ufficiale d'avvio del database del TAK Server
# (/opt/tak/db-utils/configureInDocker.sh, dal pacchetto di tak.gov). Lo script ufficiale resta com'e' e fa tutto
# il lavoro; questo file aggiunge due cose che a lui mancano, tutte e due viste in laboratorio il 26/11/2026.
#
# 1. All'avvio toglie i file "sono acceso" rimasti dall'ultimo arresto: postmaster.pid nella cartella dei dati e
#    .s.PGSQL.5432.lock accanto alle prese. Dentro c'e' il numero del processo di PostgreSQL di allora. I numeri
#    ricominciano da capo a ogni avvio del contenitore: alla partenza dopo, PostgreSQL ignora il file se quel numero
#    e' il suo o di nessuno, ma se e' di un altro programma appena acceso (e' capitato: lui aveva il 9, il suo
#    programma dei registri il 10, nel file c'era 10) crede di essere gia' in funzione e si chiude ("pg_ctl: could
#    not start server"). Lo script ufficiale non riprova: il contenitore resta acceso con nessuno dentro.
#    Toglierli qui e' sicuro: questo e' il primo programma del contenitore, quindi nessun PostgreSQL e' acceso, e la
#    cartella dei dati la usa questo contenitore soltanto.
#
# 2. Quando arriva il segnale di arresto ferma PostgreSQL con garbo. Lo script ufficiale lancia PostgreSQL e poi
#    resta in "tail -f /dev/null": il segnale non lo passa a nessuno, Docker aspetta e poi spegne tutto di forza. Ogni
#    arresto era quindi un arresto di forza, ed e' quello che lascia i file del punto 1.
#
# Lo monta servizi/compose.yaml come primo programma del contenitore (entrypoint), dalla cartella dello stack, in sola
# lettura. Variabili solo per le prove: TAKIT_AVVIO_UFFICIALE, TAKIT_CARTELLE_PRESE, TAKIT_PG_CTL, TAKIT_ATTESA_ARRESTO.

UFFICIALE=${TAKIT_AVVIO_UFFICIALE:-/opt/tak/db-utils/configureInDocker.sh}
DATI=${PGDATA:-/var/lib/postgresql/data}
PRESE=${TAKIT_CARTELLE_PRESE:-/run/postgresql /var/run/postgresql /tmp}

for cartella in $PRESE; do
  rm -f "$cartella"/.s.PGSQL.*.lock 2>/dev/null
done
if [ -e "$DATI/postmaster.pid" ]; then
  echo "takit: tolgo postmaster.pid rimasto dall'ultimo arresto (dentro c'era il numero $(head -n 1 "$DATI/postmaster.pid" 2>/dev/null))"
  rm -f "$DATI/postmaster.pid"
fi

pg_ctl_vero() {
  if [ -n "${TAKIT_PG_CTL:-}" ]; then echo "$TAKIT_PG_CTL"; return; fi
  command -v pg_ctl 2>/dev/null || ls /usr/pgsql-*/bin/pg_ctl 2>/dev/null | tail -n 1
}

ferma() {
  trap '' TERM INT
  local comando
  comando=$(pg_ctl_vero)
  if [ -n "$comando" ] && [ -s "$DATI/postmaster.pid" ]; then
    echo "takit: arresto chiesto, fermo PostgreSQL con garbo..."
    if "$comando" stop -D "$DATI" -m fast -w -t "${TAKIT_ATTESA_ARRESTO:-60}" >/dev/null 2>&1; then
      echo "takit: PostgreSQL fermato."
    else
      echo "takit: PostgreSQL non si e' fermato in tempo: alla prossima partenza rileggera' il suo diario."
    fi
  fi
  kill "$figlio" 2>/dev/null      # lo script ufficiale (fermo in "tail"): nel contenitore finirebbe comunque con questo
  exit 0
}
trap ferma TERM INT

# Con bash scritto per esteso, come lo lancia l'immagine ("/bin/bash /opt/tak/db-utils/configureInDocker.sh" nell'elenco
# dei programmi del contenitore): funziona anche se il file non ha il permesso di esecuzione.
/bin/bash "$UFFICIALE" "$@" &
figlio=$!
# "wait" torna anche per un segnale senza gestore: si riprende finche' lo script ufficiale e' acceso
while :; do
  wait "$figlio"
  codice=$?
  kill -0 "$figlio" 2>/dev/null || break
done
exit "$codice"
