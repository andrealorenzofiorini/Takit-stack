# Pezzo comune ai file dell'Hub di ICARO (prepara.sh, dopo.sh, i pulsanti, i backup, la prova di versione). Da solo non
# fa nulla: lo legge chi lo include con "source", dopo aver controllato che TAKIT_DATI e TAKIT_SEGRETI ci siano.
#
# ICARO (github.com/drmauro82/icaro) e' di un altro gestore, che lo distribuisce come immagini Docker gia' pronte nel
# suo registro privato (ghcr.io), una serie per ogni versione rilasciata (etichetta vX.Y.Z), con un permesso d'uso
# scritto. Lo stack le scarica con un token di sola lettura dato dall'amministratore, le controlla, gli da' login,
# cartelle e password. Del suo codice qui non c'e' nulla.

D=${TAKIT_DOCKER:-docker}
COMUNE_QUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
CARTELLA="$TAKIT_DATI/hub-icaro"
REGISTRI="$CARTELLA/registri"
LOGIN_ENV="$CARTELLA/login.env"          # le righe ICARO_OIDC_* per l'Hub: le scrive prepara.sh, le legge Docker
IN_USO="$CARTELLA/versione-in-uso"
# Le versioni che si possono installare, con le impronte delle loro immagini ("0.3.0 api=sha256:... worker=... edge=..."):
# - PROVATE: quelle provate dai manutentori dello stack (nel repository);
# - COMPATIBILI: quelle che su questo server hanno superato la prova su una copia (prova/prova-versione.sh, dal 13/12/2026);
# - VISTE: le impronte di ogni versione scaricata qui la prima volta. Le volte dopo devono essere uguali: un'etichetta
#   del registro si puo' spostare, l'impronta di un'immagine no.
PROVATE=${TAKIT_HUB_ICARO_PROVATE:-$COMUNE_QUI/versioni-provate.txt}
COMPATIBILI="$CARTELLA/versioni-compatibili.txt"
VISTE="$CARTELLA/versioni-viste.txt"
REGISTRO=${TAKIT_HUB_ICARO_REGISTRO:-ghcr.io/drmauro82}
API=takit-hub-icaro-api-1
LAVORATORE=takit-hub-icaro-lavoratore-1
PAGINE=takit-hub-icaro-pagine-1
DB=takit-hub-icaro-db-1
PORTA=${TAKIT_PORTA_HUB_ICARO:-19540}
NOME_PUBBLICO=${TAKIT_PAGINA:-icaro.${TAKIT_DOMINIO:-}}
# Le tabelle che non entrano nel backup: le carte OSM importate e la memoria delle ricerche. Sono le stesse che ICARO
# lascia fuori dal suo backup di ogni giorno: si ricostruiscono con gli import, e possono pesare decine di GB.
FUORI_DAL_BACKUP=(--exclude-table-data='osm_*' --exclude-table-data='overpass_cache')

segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
PASS_DB=$(segreto HUB_ICARO_DB_PASSWORD)
UTENTE_REGISTRO=$(segreto HUB_ICARO_REGISTRO_UTENTE)
TOKEN_REGISTRO=$(segreto HUB_ICARO_REGISTRO_TOKEN)
SEGRETO_LOGIN=$(sed -n 's/^ICARO_OIDC_CLIENT_SECRET=//p' "$LOGIN_ENV" 2>/dev/null | head -n 1)
# quello che finisce sullo schermo non deve mai contenere un segreto
nascondi() {
  local s=() x
  for x in "$PASS_DB" "$SEGRETO_LOGIN" "$TOKEN_REGISTRO"; do
    [ -z "$x" ] || s+=(-e "s/$x/•••/g")
  done
  if [ "${#s[@]}" -gt 0 ]; then sed "${s[@]}"; else cat; fi
}

acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = "true" ]; }

# La riga di una versione in un elenco di versioni ("0.3.0 api=sha256:... worker=sha256:... edge=sha256:..."), e
# l'impronta di un'immagine in quella riga. Le righe che iniziano con # sono commenti.
riga_della_versione() { awk -v v="$1" '$1 == v { print; exit }' "$2" 2>/dev/null; }
impronta_in_riga() { tr ' ' '\n' <<< "$1" | sed -n "s/^$2=//p" | head -n 1; }

# Rimuove dal server le immagini di una versione, con il nome dello stack e con quello del registro.
togli_immagini() {
  local nome
  for nome in api worker edge; do
    "$D" rmi "takit/hub-icaro-$nome:$1" "$REGISTRO/icaro-hub-$nome:$1" >/dev/null 2>&1 || true
  done
}

# Scarica dal registro del gestore le tre immagini della versione $1, con l'accesso dell'amministratore in una
# configurazione di Docker temporanea (non in quella del server: se ne va appena finito), e le controlla: la versione
# che le immagini dichiarano e le impronte. Le impronte attese sono quelle della riga $2, se c'e' (per esempio quelle
# appena lette dal registro), altrimenti quelle provate dai manutentori, quelle della prova su una copia, quelle viste
# qui la prima volta. Le chiama con il nome dello stack (takit/hub-icaro-*:V) e annota le impronte in VISTE la prima
# volta. Lascia in IMPRONTE la riga "V api=... worker=... edge=...". Se non riesce lascia in MOTIVO il perche', in una
# riga, e restituisce 1 (immagini diverse da quelle attese: non si usano) o 3 (accesso, registro o rete: si puo'
# riprovare).
scarica_immagini() {
  local v=$1 in_piu=${2:-} conf nome immagine scritta impronta attesa quale riga
  IMPRONTE=$v MOTIVO=""
  if [ -z "$UTENTE_REGISTRO" ] || [ -z "$TOKEN_REGISTRO" ]; then
    MOTIVO="manca l'accesso alle immagini di ICARO: premere \"Accesso alle immagini di ICARO\" nella pagina del modulo"
    return 3
  fi
  mkdir -p "$REGISTRI"
  conf=$(mktemp -d "$CARTELLA/.accesso.XXXXXX") || { MOTIVO="impossibile creare una cartella temporanea in $CARTELLA"; return 3; }
  if ! printf '%s' "$TOKEN_REGISTRO" | "$D" --config "$conf" login "${REGISTRO%%/*}" -u "$UTENTE_REGISTRO" --password-stdin \
       > "$REGISTRI/accesso.log" 2>&1; then
    rm -rf "$conf"
    tail -n 3 "$REGISTRI/accesso.log" | nascondi | cut -c1-200 | sed 's/^/    /'
    MOTIVO="il registro delle immagini non accetta l'accesso di $UTENTE_REGISTRO: token scaduto o revocato? Ripetere \"Accesso alle immagini di ICARO\" con un token nuovo"
    return 3
  fi
  for nome in api worker edge; do
    echo "  download dell'immagine $nome della $v..."
    if ! "$D" --config "$conf" pull "$REGISTRO/icaro-hub-$nome:$v" > "$REGISTRI/scarico-$nome-$v.log" 2>&1; then
      rm -rf "$conf"
      if grep -qiE "manifest unknown|not found" "$REGISTRI/scarico-$nome-$v.log"; then
        MOTIVO="nel registro di ICARO non c'è l'immagine $nome della versione $v: forse il gestore l'ha rimossa. \"Versioni di ICARO pubblicate\" elenca quelle disponibili"
      elif grep -qiE "denied|unauthori[sz]ed|forbidden" "$REGISTRI/scarico-$nome-$v.log"; then
        MOTIVO="il registro non consente a $UTENTE_REGISTRO di scaricare la versione $v: lettura delle immagini non concessa dal gestore di ICARO, oppure versione assente"
      else
        tail -n 6 "$REGISTRI/scarico-$nome-$v.log" | nascondi | cut -c1-220 | sed 's/^/    /'
        MOTIVO="download dell'immagine $nome della versione $v non riuscito"
      fi
      return 3
    fi
  done
  rm -rf "$conf"
  for nome in api worker edge; do
    immagine="$REGISTRO/icaro-hub-$nome:$v"
    scritta=$("$D" image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$immagine" 2>/dev/null) || scritta=""
    [ "$scritta" != "<no value>" ] || scritta=""        # cosi' Docker indica un'etichetta che non c'e'
    if [ "$scritta" != "$v" ]; then
      MOTIVO="l'immagine $nome dichiara la versione \"${scritta:-nessuna}\", non la $v: da segnalare al gestore di ICARO"
      return 1
    fi
    impronta=$("$D" image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$immagine" 2>/dev/null \
               | sed -n "s#^$REGISTRO/icaro-hub-$nome@##p" | head -n 1)
    if ! [[ $impronta =~ ^sha256:[0-9a-f]{64}$ ]]; then
      MOTIVO="impossibile leggere l'impronta dell'immagine $nome"
      return 3
    fi
    attesa=""
    for quale in "$in_piu|letta dal registro poco prima" \
                 "$(riga_della_versione "$v" "$PROVATE")|provata dai manutentori dello stack" \
                 "$(riga_della_versione "$v" "$COMPATIBILI")|provata su una copia su questo server" \
                 "$(riga_della_versione "$v" "$VISTE")|scaricata su questo server la prima volta"; do
      attesa=$(impronta_in_riga "${quale%%|*}" "$nome")
      [ -z "$attesa" ] || break
    done
    if [ -n "$attesa" ] && [ "$attesa" != "$impronta" ]; then
      echo "    impronta attesa:  $attesa"
      echo "    impronta trovata: $impronta"
      MOTIVO="l'immagine $nome della versione $v non è quella ${quale#*|}: con lo stesso numero di versione ci sono immagini diverse. Da segnalare al gestore di ICARO"
      return 1
    fi
    IMPRONTE+=" $nome=$impronta"
  done
  for nome in api worker edge; do
    if ! "$D" tag "$REGISTRO/icaro-hub-$nome:$v" "takit/hub-icaro-$nome:$v"; then
      MOTIVO="impossibile assegnare il nome dello stack all'immagine $nome"
      return 3
    fi
  done
  riga=$(riga_della_versione "$v" "$VISTE")
  [ -n "$riga" ] || printf '%s\n' "$IMPRONTE" >> "$VISTE"
  return 0
}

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
