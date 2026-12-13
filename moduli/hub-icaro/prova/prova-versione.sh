#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova dell'Hub di ICARO con lo stack (13/12/2026, Andrea: "non possiamo
# avere lo stesso approccio che usiamo con gli altri moduli?"). Le versioni nuove si verificano da sole, come per il
# login e i flussi: senza attendere un aggiornamento dello stack.
#
# Leggero (parte da solo dopo il controllo degli aggiornamenti): immagini.py legge dal registro del gestore, senza
# scaricarle, le tre immagini della versione. Che ci siano per questo server, che dichiarino quella versione, che non
# siano diverse da quelle gia' note con lo stesso numero, e il patto con lo stack se il gestore lo scrive. Non basta a
# dire se la versione si avvia come lo stack la avvia: esce con 4, "da verificare", e il server la prova su una copia,
# di notte e solo se e' libero (o a mano, "Prova su una copia").
#
# A fondo (TAKIT_PROVA_A_FONDO=1). L'Hub in uso non viene toccato: si scaricano le immagini della versione nuova e si
# avviano su una rete chiusa (compose.yaml, qui accanto) con una copia del database di questo server (senza i dati
# delle carte OSM, della memoria delle ricerche e dell'altimetria) e una copia dei dati dell'Hub. Si verifica, come
# fa lo stack con l'Hub vero:
#   - che il programma parta con quei dati (alla partenza ICARO aggiorna il database alla sua forma);
#   - che risponda attraverso le pagine, con la versione giusta, e che passi il collegamento continuo (Socket.IO);
#   - che usi il login di questo server;
#   - che la pagina pubblica sulla privacy mostri l'email scelta all'installazione e nessun altro indirizzo;
#   - che il lavoratore legga i suoi orari (supercronic -test).
# Se la versione passa, le sue immagini restano sul server (l'aggiornamento non le riscarica) e la versione si annota
# in versioni-compatibili.txt; se non passa, le immagini si rimuovono.
#
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 4 se e' da verificare, 3 se il controllo non si e' potuto
# fare. Il motivo, in una riga, in $TAKIT_PROVA/esito.txt. La copia la spegne e la rimuove il motore, comunque vada.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
V=$TAKIT_VERSIONE_DA_PROVARE

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

# --- leggero: le immagini nel registro
python3 -I "$QUI/immagini.py"
codice=$?
[ "$codice" = 4 ] || exit "$codice"
[ "${TAKIT_PROVA_A_FONDO:-}" = 1 ] || exit 4

# --- a fondo: la versione nuova su una copia dell'Hub
: "${TAKIT_PROVA_PROGETTO:?}" "${TAKIT_DOMINIO:?}"
export HUB_ICARO_VERSIONE="$V" TAKIT_PROVA TAKIT_DOMINIO
P=$TAKIT_PROVA_PROGETTO
DB_COPIA="$P-hub-icaro-db-1"
API_COPIA="$P-hub-icaro-api-1"
ATTESA_AVVIO=${TAKIT_PROVA_ATTESA_AVVIO:-900}     # la prima partenza aggiorna la copia del database: puo' volerci
ATTESA_DOMANDE=${TAKIT_PROVA_ATTESA_DOMANDE:-120}
ATTESA_DB=${TAKIT_PROVA_ATTESA_DB:-180}
PAUSA=${TAKIT_PROVA_PAUSA:-5}
LIMITE_DATI_MB=${TAKIT_PROVA_LIMITE_DATI_MB:-500}

copia() { "$D" compose --project-name "$P" --project-directory "$QUI" --env-file "$TAKIT_SEGRETI" -f "$QUI/compose.yaml" "$@"; }
ultima_riga_di_errore() {
  "$D" logs --tail 80 "$API_COPIA" 2>&1 | grep -iE "error|exception|traceback|fatal|refused" | tail -n 1 | nascondi | cut -c1-180
}
non_compatibile() {   # le immagini di una versione che non passa non servono: si rimuovono
  togli_immagini "$V"
  esito 1 "$1"
}
python_nella_copia() { "$D" exec -i "$@" "$API_COPIA" python3 -; }

echo "== Hub di ICARO $V su una copia dei dati di questo server"
acceso "$DB" || esito 3 "il database dell'Hub di ICARO in uso non è attivo: impossibile copiarlo"

# --- lo spazio: la copia (il file con la copia del database e il database della copia) non deve riempire il disco del
# server. Si stima dal peso delle tabelle che si copiano, con un margine per i dati dell'Hub e per il resto del server
dimensione=$("$D" exec "$DB" psql -At -U icaro_user -d icaro_gis -c "SELECT (coalesce(sum(pg_total_relation_size(c.oid)), 0) / 1048576)::bigint
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'public' AND c.relkind IN ('r', 'm')
  AND c.relname NOT LIKE 'osm\\_%' AND c.relname NOT IN ('overpass_cache', 'dem_rasters')" 2>/dev/null)
[[ $dimensione =~ ^[0-9]+$ ]] || esito 3 "impossibile leggere la dimensione del database dell'Hub in uso"
serve=$((2 * dimensione + 1536))
libero=$(df -Pm "$TAKIT_PROVA" 2>/dev/null | awk 'NR==2 {print $4}')
if [[ $libero =~ ^[0-9]+$ ]] && [ "$libero" -lt "$serve" ]; then
  esito 3 "spazio libero sul disco insufficiente per la copia dell'Hub: $libero MB, ne servono $serve (database da copiare: $dimensione MB)"
fi

# --- le immagini
echo "  download e verifica delle immagini della $V (la prima volta può richiedere alcuni minuti)..."
scarica_immagini "$V" "$(cat "$TAKIT_PROVA/impronte.txt" 2>/dev/null)"
case $? in
  0) echo "  ✔ immagini scaricate e verificate" ;;
  1) non_compatibile "$MOTIVO" ;;
  *) esito 3 "$MOTIVO" ;;
esac

# --- la copia del database e dei dati
echo "  copia del database dell'Hub (senza i dati delle carte OSM, della memoria delle ricerche e dell'altimetria)..."
mkdir -p "$TAKIT_PROVA/database" "$TAKIT_PROVA/dati" "$TAKIT_PROVA/tak-vuota"
estensioni=$("$D" exec "$DB" psql -At -U icaro_user -d icaro_gis \
               -c "SELECT extname FROM pg_extension WHERE extname <> 'plpgsql' ORDER BY 1" 2>/dev/null) \
  || esito 3 "impossibile leggere le estensioni del database dell'Hub in uso"
"$D" exec "$DB" pg_dump -U icaro_user --schema=public --no-owner --no-privileges "${FUORI_DAL_BACKUP[@]}" \
    --exclude-table-data=dem_rasters icaro_gis > "$TAKIT_PROVA/icaro.sql" 2>/dev/null && [ -s "$TAKIT_PROVA/icaro.sql" ] \
  || esito 3 "impossibile copiare il database dell'Hub in uso"
peso=$(du -sm "$CARTELLA/dati" 2>/dev/null | cut -f1)
if [ -n "$peso" ] && [ "$peso" -le "$LIMITE_DATI_MB" ]; then
  cp -a "$CARTELLA/dati/." "$TAKIT_PROVA/dati/" 2>/dev/null || esito 3 "impossibile copiare i dati dell'Hub in uso"
else
  echo "  ! dati dell'Hub non copiati (${peso:-?} MB): la copia parte con i dati vuoti"
fi
for f in login.env hub.env; do
  [ ! -f "$CARTELLA/$f" ] || install -m 600 "$CARTELLA/$f" "$TAKIT_PROVA/$f" || esito 3 "impossibile copiare $f"
done
chmod 755 "$TAKIT_PROVA/tak-vuota"
for c in dati tak-vuota; do
  chown -R 1000:1000 "$TAKIT_PROVA/$c" 2>/dev/null || [ -n "${TAKIT_PROVA_SENZA_CHOWN:-}" ] \
    || esito 3 "impossibile assegnare la cartella $c della copia all'utente dei contenitori"
done
copia up -d hub-icaro-db > "$TAKIT_PROVA/avvio.log" 2>&1 || esito 3 "la copia del database non si avvia"
# "pronto" si chiede dalla rete (-h 127.0.0.1): un database nuovo, mentre si prepara, avvia per qualche secondo un
# PostgreSQL provvisorio che risponde solo dalla porta interna (lo stesso accorgimento della prova del login)
inizio=$SECONDS
until "$D" exec "$DB_COPIA" pg_isready -q -h 127.0.0.1 -U icaro_user -d icaro_gis >/dev/null 2>&1; do
  [ $((SECONDS - inizio)) -lt "$ATTESA_DB" ] || esito 3 "la copia del database non risponde"
  sleep 2
done
# le estensioni del database in uso (PostGIS e quelle che ICARO ha aggiunto, per esempio per l'altimetria), poi i dati
for e in $estensioni; do
  [[ $e =~ ^[a-z0-9_]{1,63}$ ]] || continue
  "$D" exec "$DB_COPIA" psql -q -v ON_ERROR_STOP=1 -U icaro_user -d icaro_gis -c "CREATE EXTENSION IF NOT EXISTS \"$e\" CASCADE" \
      >> "$TAKIT_PROVA/carico.log" 2>&1 || esito 3 "impossibile preparare l'estensione $e nella copia del database"
done
# Una copia del solo schema "public" inizia con CREATE SCHEMA public, che in un database nuovo c'e' gia': quella riga
# si salta (provato con PostgreSQL vero: senza, il caricamento si ferma subito).
if ! sed '/^CREATE SCHEMA public;$/d' "$TAKIT_PROVA/icaro.sql" \
     | "$D" exec -i "$DB_COPIA" psql -q -v ON_ERROR_STOP=1 -U icaro_user -d icaro_gis >> "$TAKIT_PROVA/carico.log" 2>&1; then
  # il motivo, senza i dati: solo le righe che dicono l'errore (non quelle "CONTEXT", che riportano il contenuto)
  grep -E "ERROR:|FATAL:|server closed|could not connect" "$TAKIT_PROVA/carico.log" 2>/dev/null | head -n 3 | nascondi | cut -c1-200 | sed 's/^/    /'
  esito 3 "impossibile caricare la copia del database"
fi
rm -f "$TAKIT_PROVA/icaro.sql"
echo "  ✔ copia del database pronta"

# --- la versione nuova, sulla copia
echo "  avvio dell'Hub di ICARO $V sulla copia (il primo avvio aggiorna il database: alcuni minuti)..."
copia up -d hub-icaro-api hub-icaro-pagine >> "$TAKIT_PROVA/avvio.log" 2>&1 \
  || esito 3 "avvio della copia dell'Hub di ICARO $V non riuscito"
inizio=$SECONDS
while :; do
  if [ "$("$D" inspect -f '{{.State.Running}}' "$API_COPIA" 2>/dev/null)" != "true" ]; then
    riga=$(ultima_riga_di_errore)
    non_compatibile "l'Hub di ICARO $V non si avvia con i dati di questo server${riga:+: $riga}"
  fi
  if python_nella_copia >/dev/null 2>&1 <<'PY'
import urllib.request
urllib.request.urlopen("http://127.0.0.1:5000/api/health", timeout=10)
PY
  then break; fi
  if [ $((SECONDS - inizio)) -ge "$ATTESA_AVVIO" ]; then
    # acceso ma muto: puo' dipendere dal server (lento, occupato), non per forza dalla versione. Si riprova la notte
    # dopo; dopo tre tentativi andati a vuoto arriva un'email
    riga=$(ultima_riga_di_errore)
    esito 3 "la copia dell'Hub di ICARO $V non risponde dopo $((ATTESA_AVVIO / 60)) minuti${riga:+: $riga}"
  fi
  sleep "$PAUSA"
done
echo "  ✔ Hub di ICARO $V avviato sulla copia"

# --- le domande dello stack
ATTESA_VERSIONE="$V"
ATTESO_LOGIN=$(sed -n 's/^ICARO_OIDC_ISSUER=//p' "$TAKIT_PROVA/login.env" 2>/dev/null | head -n 1)
ATTESO_CONTATTO=$(sed -n 's/^ICARO_CONTACT_EMAIL=//p' "$TAKIT_PROVA/hub.env" 2>/dev/null | head -n 1)
export ATTESA_VERSIONE ATTESO_LOGIN ATTESO_CONTATTO
inizio=$SECONDS
while :; do
  riga=$(python_nella_copia -e ATTESA_VERSIONE -e ATTESO_LOGIN -e ATTESO_CONTATTO < "$QUI/domande.py" 2>/dev/null | tail -n 1)
  case "$riga" in
    OK) break ;;
    NO\ *) non_compatibile "Hub di ICARO $V: ${riga#NO }" ;;
  esac
  if [ "$("$D" inspect -f '{{.State.Running}}' "$API_COPIA" 2>/dev/null)" != "true" ]; then
    riga=$(ultima_riga_di_errore)
    non_compatibile "l'Hub di ICARO $V si è fermato sulla copia${riga:+: $riga}"
  fi
  if [ $((SECONDS - inizio)) -ge "$ATTESA_DOMANDE" ]; then
    motivo=${riga#ASPETTA }
    esito 3 "la copia dell'Hub di ICARO $V non ha risposto alle domande dello stack (${motivo:-nessuna risposta})"
  fi
  sleep "$PAUSA"
done
echo "  ✔ stato, versione, login di questo server, pagina sulla privacy, pagine e collegamento continuo corretti"

# --- il lavoratore: legge i suoi orari? (non si avvia: i suoi lavori scaricano meteo e radar da internet)
comando=$("$D" image inspect --format '{{json .Config.Cmd}}' "takit/hub-icaro-worker:$V" 2>/dev/null)
lettura=$(printf '%s' "$comando" | python3 -I -c '
import json, os, sys
try:
    c = json.load(sys.stdin)
except ValueError:
    c = None
if isinstance(c, list) and len(c) >= 2 and all(isinstance(x, str) for x in c) and os.path.basename(c[0]) == "supercronic":
    print(c[0] + "\n" + c[-1])
')
if [ -n "$lettura" ]; then
  programma=${lettura%%$'\n'*}
  orari=${lettura#*$'\n'}
  if ! "$D" run --rm --network none --user 1000:1000 --label "com.docker.compose.project=$P" --entrypoint "$programma" \
         "takit/hub-icaro-worker:$V" -test "$orari" > "$TAKIT_PROVA/orari.log" 2>&1; then
    riga=$(grep -iE "error|invalid|fail" "$TAKIT_PROVA/orari.log" | head -n 1 | nascondi | cut -c1-160)
    non_compatibile "il lavoratore dell'Hub di ICARO $V non legge i suoi orari${riga:+: $riga}"
  fi
  echo "  ✔ il lavoratore legge i suoi orari"
else
  echo "  ! il lavoratore si avvia in un modo diverso dal previsto: orari non verificati"
fi

# --- compatibile: la versione si annota (senza, l'aggiornamento non la installerebbe), le immagini restano
[ -n "$(riga_della_versione "$V" "$COMPATIBILI")" ] || printf '%s\n' "$IMPRONTE" >> "$COMPATIBILI" \
  || esito 3 "impossibile annotare la versione $V tra quelle verificate ($COMPATIBILI)"
esito 0 "l'Hub di ICARO $V si avvia con una copia dei dati di questo server e risponde come richiesto dallo stack"
