#!/usr/bin/env bash
# Controlla il database del TAK Server: quanto e' grande e quante righe cancellate non sono ancora state
# ripulite. Se le righe da ripulire sono piu' di un milione fa la pulizia ordinaria ("VACUUM ANALYZE"), che
# si puo' fare a TAK Server acceso e non blocca nessuno. Non cancella nessun dato: quanto tenere lo decide la
# conservazione dei dati impostata nella pagina di amministrazione del TAK Server.
# Lo stack lo fa anche da solo, ogni notte (TAKIT_DI_NOTTE=1): allora parla solo se ha fatto la pulizia o se
# c'e' qualcosa da guardare.
#
# Soglie dal "Guard Dog" di infra-TAK 10.4.1-alpha (scripts/guarddog/tak-cotdb-watch.sh e tak-auto-vacuum.sh;
# Copyright (C) 2026 Andreas Johansson, TAKWERX; AGPL-3.0-or-later): avviso a 25 GB, errore a 40 GB, pulizia
# sopra un milione di righe morte. Riscritto il 19/11/2026 per un database che gira in un contenitore.
# NON presi da li', apposta: la cancellazione a pezzi dei dati scaduti e la compattazione con pg_repack.
# Dalla alfa.50 dice anche per quanto tempo il TAK Server tiene i dati (conservazione.py riga).
# Dalla alfa.54 guarda anche il diario di PostgreSQL (pg_wal): il pacchetto 5.8 accende un archivio del diario che non
# ha dove scrivere, e finche' fallisce i file del diario si accumulano senza limite (servizi/comune.sh,
# sistema_il_diario, lo toglie a ogni installazione). Qui si vede se sta succedendo.
set -uo pipefail
D=${TAKIT_DOCKER:-docker}
DB=${TAKIT_GUARDIA_DB:-takit-nucleo-tak-db-1}
NOTTE=${TAKIT_DI_NOTTE:-}
AVVISO_GB=25; ERRORE_GB=40; MORTE=1000000

chiedi() { timeout 60 "$D" exec "$DB" psql -U postgres -d cot -tAc "$1" 2>/dev/null | tr -d '[:space:]'; }
numero() { case "$1" in ''|*[!0-9]*) echo "" ;; *) echo "$1" ;; esac; }

if ! "$D" inspect "$DB" >/dev/null 2>&1; then
  [ -n "$NOTTE" ] && exit 0          # TAK Server non installato o spento: di notte non e' una notizia
  echo "== In breve"; echo "ERRORE: il database del TAK Server non e' acceso."; exit 1
fi
byte=$(numero "$(chiedi "SELECT COALESCE(pg_database_size('cot'),0)")")
morte=$(numero "$(chiedi "SELECT COALESCE(SUM(n_dead_tup),0)::bigint FROM pg_stat_user_tables")")
if [ -z "$byte" ] || [ -z "$morte" ]; then
  echo "== In breve"
  echo "ERRORE: il database del TAK Server non risponde alle domande fatte da dentro il suo contenitore."
  echo "  Se il TAK Server funziona non e' urgente: va segnalato ai manutentori dello stack, con un rapporto per l'assistenza."
  exit 1
fi
gb=$(( byte / 1073741824 )); mb=$(( byte / 1048576 ))
pulito=""; codice=0
# il diario: quanto occupa, e se l'ultimo tentativo di archiviarlo e' fallito (vuoto = il database non l'ha detto)
diario=$(numero "$(chiedi "SELECT COALESCE(SUM(size),0)::bigint FROM pg_ls_waldir()")")
fermo=$(numero "$(chiedi "SELECT (last_failed_time IS NOT NULL AND (last_archived_time IS NULL OR last_failed_time > last_archived_time))::int FROM pg_stat_archiver")")
diario_mb=""; [ -n "$diario" ] && diario_mb=$(( diario / 1048576 ))
if [ "$morte" -ge "$MORTE" ]; then
  [ -z "$NOTTE" ] && echo "  $morte righe eliminate da ripulire: pulizia ordinaria in corso (puo' durare alcuni minuti)..."
  if timeout 3000 "$D" exec "$DB" psql -U postgres -d cot -qc "VACUUM ANALYZE" >/dev/null 2>&1; then pulito=fatta; else pulito=fallita; fi
fi
if [ -n "$NOTTE" ] && [ -z "$pulito" ] && [ "$gb" -lt "$AVVISO_GB" ] && [ "${fermo:-0}" != 1 ]; then exit 0; fi
echo "== In breve"
if [ "$gb" -ge "$ERRORE_GB" ]; then
  echo "ERRORE: il database del TAK Server occupa $gb GB (oltre $ERRORE_GB). Va accorciata la conservazione dei dati nella"
  echo "  pagina di amministrazione del TAK Server (Data Retention), poi serve una compattazione eseguita dai manutentori dello stack."
  codice=1
elif [ "$gb" -ge "$AVVISO_GB" ]; then
  echo "  Da verificare: il database del TAK Server occupa $gb GB (oltre $AVVISO_GB). Controllare la conservazione dei dati"
  echo "  nella pagina di amministrazione del TAK Server (Data Retention)."
elif [ "$gb" -ge 1 ]; then echo "✔ Il database del TAK Server occupa $gb GB."
else echo "✔ Il database del TAK Server occupa $mb MB."
fi
case "$pulito" in
  fatta)   echo "✔ Pulizia ordinaria eseguita: c'erano $morte righe eliminate da ripulire." ;;
  fallita) echo "ERRORE: la pulizia ordinaria non e' riuscita ($morte righe eliminate da ripulire)."; codice=1 ;;
  *)       echo "  Righe eliminate da ripulire: $morte (la pulizia si avvia sopra un milione)." ;;
esac
if [ "${fermo:-0}" = 1 ]; then
  echo "! Il diario del database non viene smaltito${diario_mb:+ (ora occupa $diario_mb MB)}: l'archivio che il pacchetto del TAK Server"
  echo "  attiva non ha dove scrivere, e finche' fallisce i file si accumulano. Soluzione: nella pagina del TAK Server,"
  echo "  Manutenzione, \"Aggiorna l'installazione\" (lo disattiva automaticamente)."
elif [ -n "$diario_mb" ]; then
  echo "  Diario del database: $diario_mb MB, viene smaltito."
fi
# Per quanto tempo il TAK Server tiene i dati: di fabbrica per sempre. Una riga sola, che non fa mai fallire il
# controllo (se il TAK Server non risponde lo dicono gia' gli altri controlli).
if [ -n "${TAKIT_IMPIANTO:-}" ]; then
  timeout 45 python3 "$(dirname "$0")/conservazione.py" riga --impianto "$TAKIT_IMPIANTO" 2>/dev/null || true
fi
exit "$codice"
