#!/usr/bin/env bash
# Rimettere un database PostgreSQL che gira in un contenitore dello stack, da un file scritto da pg_dump (testo SQL).
# Lo usano i file "rimetti" dei moduli (formato 9 delle schede), che il ripristino dei backup lancia a modulo spento:
#
#   source "$(dirname "$0")/../../../strumenti/rimetti-database.sh"
#   rimetti_il_database CONTENITORE UTENTE DATABASE FILE.sql "nome da dire alle persone"
#
# Come lavora, perche' un guaio a meta' non lasci il modulo senza database:
# 1. accende il solo contenitore del database e aspetta che risponda;
# 2. carica il file in un database NUOVO (DATABASE_rimesso), tutto in una volta (una transazione sola): se una riga non
#    va, del caricamento non resta niente e il database di prima e' ancora li', intatto;
# 3. solo se il caricamento e' riuscito scambia i due database rinominandoli, poi toglie quello di prima.
# Il database nuovo ha il proprietario, la codifica e l'ordinamento di quello di prima e nasce da template0, vuoto: le
# estensioni (PostGIS per il TAK Server) le crea il file stesso, come le aveva il database da cui e' stato esportato.
# Il file si carica con il psql dello stesso contenitore che l'ha scritto (pg_dump e psql della stessa versione).

rimetti_il_database() {
  local contenitore=$1 utente=$2 nome=$3 file=$4 chi=${5:-$3}
  local D=${TAKIT_DOCKER:-docker} nuovo="${3}_rimesso" vecchio="${3}_prima" i errori riga
  for x in "$utente" "$nome"; do
    if ! [[ "$x" =~ ^[a-z][a-z0-9_]{0,40}$ ]]; then
      echo "ERRORE: nome di database o di utente non valido: $x"
      return 2
    fi
  done
  if [ ! -s "$file" ]; then
    echo "ERRORE: nel backup manca $(basename "$file"), il database di $chi"
    return 1
  fi
  if ! "$D" start "$contenitore" >/dev/null 2>&1; then
    echo "ERRORE: il database di $chi ($contenitore) non si accende"
    return 1
  fi
  for i in $(seq 1 "${TAKIT_ATTESA_DATABASE:-90}"); do
    "$D" exec "$contenitore" pg_isready -U "$utente" -q >/dev/null 2>&1 && break
    sleep 2
  done
  _sql() { "$D" exec "$contenitore" psql -U "$utente" -d postgres -v ON_ERROR_STOP=1 -qtAX -c "$1"; }
  if ! _sql "SELECT 1" >/dev/null 2>&1; then
    echo "ERRORE: il database di $chi non risponde"
    return 1
  fi
  # com'era fatto quello di prima: lo stesso proprietario (chi lo usa), la stessa codifica, lo stesso ordinamento
  local com_era proprietario codifica ordine tipo
  com_era=$(_sql "SELECT pg_get_userbyid(datdba) || '|' || pg_encoding_to_char(encoding) || '|' || datcollate || '|' || datctype FROM pg_database WHERE datname = '$nome'" 2>/dev/null)
  IFS='|' read -r proprietario codifica ordine tipo <<< "$com_era"
  local come="OWNER \"${proprietario:-$utente}\" TEMPLATE template0"
  if [[ "$codifica" =~ ^[A-Za-z0-9_]{1,20}$ ]] && [[ "$ordine" =~ ^[A-Za-z0-9_.@-]{1,40}$ ]] && [[ "$tipo" =~ ^[A-Za-z0-9_.@-]{1,40}$ ]]; then
    come="$come ENCODING '$codifica' LC_COLLATE '$ordine' LC_CTYPE '$tipo'"
  fi
  if ! [[ "${proprietario:-$utente}" =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]]; then
    echo "ERRORE: il proprietario del database di $chi ha un nome che non so scrivere: $proprietario"
    return 1
  fi
  _sql "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$nuovo' AND pid <> pg_backend_pid()" >/dev/null 2>&1
  if ! _sql "DROP DATABASE IF EXISTS \"$nuovo\"" >/dev/null || ! _sql "CREATE DATABASE \"$nuovo\" $come" >/dev/null; then
    echo "ERRORE: non riesco a creare il database nuovo per $chi: il database di prima è rimasto com'era"
    return 1
  fi
  errori=$(mktemp)
  echo "  carico il database di $chi ($(du -h "$file" | cut -f1))..."
  if ! "$D" exec -i "$contenitore" psql -U "$utente" -d "$nuovo" -v ON_ERROR_STOP=1 -1 -qX -o /dev/null -f - \
       < "$file" 2> "$errori" > /dev/null; then
    riga=$(grep -v '^\s*$' "$errori" | tail -n 1 | cut -c1-220)
    rm -f "$errori"
    _sql "DROP DATABASE IF EXISTS \"$nuovo\"" >/dev/null 2>&1
    echo "ERRORE: il database di $chi del backup non si carica (${riga:-errore sconosciuto}): il database di prima è rimasto com'era"
    return 1
  fi
  rm -f "$errori"
  # lo scambio: quello di prima prende un altro nome, quello caricato prende il suo; poi quello di prima si toglie
  _sql "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('$nome', '$nuovo', '$vecchio') AND pid <> pg_backend_pid()" >/dev/null 2>&1
  _sql "DROP DATABASE IF EXISTS \"$vecchio\"" >/dev/null 2>&1
  local c_era=""
  if [ -n "$(_sql "SELECT 1 FROM pg_database WHERE datname = '$nome'" 2>/dev/null)" ]; then
    if ! _sql "ALTER DATABASE \"$nome\" RENAME TO \"$vecchio\"" >/dev/null; then
      _sql "DROP DATABASE IF EXISTS \"$nuovo\"" >/dev/null 2>&1
      echo "ERRORE: il database di $chi è ancora in uso e non si può scambiare: il database di prima è rimasto com'era"
      return 1
    fi
    c_era=si
  fi
  if ! _sql "ALTER DATABASE \"$nuovo\" RENAME TO \"$nome\"" >/dev/null; then
    [ -n "$c_era" ] && _sql "ALTER DATABASE \"$vecchio\" RENAME TO \"$nome\"" >/dev/null 2>&1
    _sql "DROP DATABASE IF EXISTS \"$nuovo\"" >/dev/null 2>&1
    echo "ERRORE: non riesco a mettere al suo posto il database di $chi caricato dal backup: il database di prima è rimasto com'era"
    return 1
  fi
  if [ -n "$c_era" ] && ! _sql "DROP DATABASE IF EXISTS \"$vecchio\"" >/dev/null 2>&1; then
    echo "! il database di $chi di prima è rimasto accanto con il nome $vecchio: occupa spazio, ma non serve più"
  fi
  echo "✔ database di $chi rimesso"
  return 0
}
