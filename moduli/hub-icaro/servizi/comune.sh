# Pezzo comune ai file dell'Hub di ICARO (prepara.sh, dopo.sh, il pulsante dei controlli, i backup). Da solo non fa
# nulla: lo legge chi lo include con "source", dopo aver controllato che TAKIT_DATI e TAKIT_SEGRETI ci siano.
#
# ICARO (github.com/drmauro82/icaro) e' di un altro gestore e il repository e' privato: lo stack ne scarica una
# versione etichettata con una chiave di sola lettura nata su questo server, costruisce le immagini con i suoi file
# di costruzione e gli da' login, cartelle e password. Del suo codice qui non c'e' nulla.

D=${TAKIT_DOCKER:-docker}
CARTELLA="$TAKIT_DATI/hub-icaro"
SORGENTE="$CARTELLA/sorgente"            # il codice di ICARO, una cartella per versione
REGISTRI="$CARTELLA/costruzione"
CHIAVE="$CARTELLA/chiave/id_ed25519"     # la chiave di sola lettura per il repository (la parte pubblica va al gestore)
LOGIN_ENV="$CARTELLA/login.env"          # le righe ICARO_OIDC_* per l'Hub: le scrive prepara.sh, le legge Docker
IN_USO="$CARTELLA/versione-in-uso"
PROGETTO=${TAKIT_HUB_ICARO_PROGETTO:-git@github.com:drmauro82/icaro.git}
API=takit-hub-icaro-api-1
LAVORATORE=takit-hub-icaro-lavoratore-1
PAGINE=takit-hub-icaro-pagine-1
DB=takit-hub-icaro-db-1
PORTA=${TAKIT_PORTA_HUB_ICARO:-19520}
NOME_PUBBLICO=${TAKIT_PAGINA:-icaro.${TAKIT_DOMINIO:-}}
# Le tabelle che non entrano nel backup: carte OSM importate, altimetria e memoria delle ricerche. Si ricostruiscono
# con gli import di ICARO, e possono pesare decine di GB.
FUORI_DAL_BACKUP=(--exclude-table-data='osm_*' --exclude-table-data='dem_rasters' --exclude-table-data='overpass_cache')

segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
PASS_DB=$(segreto HUB_ICARO_DB_PASSWORD)
SEGRETO_LOGIN=$(sed -n 's/^ICARO_OIDC_CLIENT_SECRET=//p' "$LOGIN_ENV" 2>/dev/null | head -n 1)
# quello che finisce sullo schermo non deve mai contenere un segreto
nascondi() {
  local s=()
  [ -z "$PASS_DB" ] || s+=(-e "s/$PASS_DB/•••/g")
  [ -z "$SEGRETO_LOGIN" ] || s+=(-e "s/$SEGRETO_LOGIN/•••/g")
  if [ "${#s[@]}" -gt 0 ]; then sed "${s[@]}"; else cat; fi
}

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = "true" ]; }

# Chiede all'Hub come sta (/api/health, senza login). Lascia in SALUTE una parola (SANO | PARTE | SPENTO) e in
# VERSIONE_HUB la versione che l'Hub dice di essere.
salute_dell_hub() {
  local riga
  riga=$(PORTA="$PORTA" python3 -I - <<'PY' 2>/dev/null || echo "SPENTO"
import json, os, re, urllib.error, urllib.request
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}/api/health", timeout=8) as r:
        d = json.loads(r.read(200000).decode())
    v = re.sub(r"[^0-9A-Za-z._+-]", "", str(d.get("version") or ""))[:40]
    print(("SANO" if d.get("ok") is True else "PARTE") + " " + v)
except urllib.error.HTTPError:
    print("PARTE")
except Exception:
    print("SPENTO")
PY
)
  read -r SALUTE VERSIONE_HUB <<< "$riga"
  [ "$SALUTE" = "SANO" ]
}

# Chiede all'Hub quale login usa (/api/auth/oidc/status). Lascia in LOGIN_HUB: GIUSTO | ALTRO <indirizzo> | SPENTO | NON-SO
login_dell_hub() {
  local atteso
  atteso=$(sed -n 's/^ICARO_OIDC_ISSUER=//p' "$LOGIN_ENV" 2>/dev/null | head -n 1)
  LOGIN_HUB=$(PORTA="$PORTA" ATTESO="$atteso" python3 -I - <<'PY' 2>/dev/null || echo "NON-SO"
import json, os, re, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}/api/auth/oidc/status", timeout=8) as r:
    d = json.loads(r.read(200000).decode())
if not d.get("enabled"):
    print("SPENTO")
else:
    letto = str(d.get("issuer") or "").rstrip("/")
    print("GIUSTO" if letto and letto == os.environ["ATTESO"].rstrip("/") else "ALTRO " + re.sub(r"[^A-Za-z0-9:/._-]", "", letto)[:120])
PY
)
  [ "$LOGIN_HUB" = "GIUSTO" ]
}
