#!/usr/bin/env bash
# Pulsante "Diagnosi per il gestore di ICARO" (13/12/2026). Per capire un problema il gestore di ICARO chiede il file
# che crea "bash icaro-setup.sh diagnosi" del suo pacchetto (icaro-hub-stack, dalla 0.3.1 aggiornata). Quello script
# su un server con lo stack non serve: cerca il .env e il compose.takit.yml del pacchetto, che qui non ci sono (l'Hub
# l'ha installato la console), e si ferma con "Manca .env: lancia prima bash icaro-setup.sh"; quella installazione
# metterebbe un secondo Hub accanto a questo. Questo pulsante crea lo stesso file dall'Hub dello stack:
#   icaro-diagnosi-AAAAMMGG-hhmmss/ con i file che il gestore conosce (env-senza-segreti.txt, sistema.txt, docker.txt,
#   compose-config.txt, ps.txt, immagini.txt, log-api.txt, log-worker.txt, log-db.txt, log-edge.txt, health.json,
#   cartelle.txt), e in piu' LEGGIMI.txt (come e' fatto l'Hub nello stack: contenitori, cartelle, impostazioni),
#   tak-status.json, controllo-dello-stack.txt ("Controlla l'Hub di ICARO") e log-lavori/ (le ultime righe dei
#   registri dei lavori del lavoratore, cron-logs, dalla 0.3.2).
# Prima di impacchettare si sostituiscono con *** i valori del file dei segreti dello stack, quelli segreti del login
# (login.env, hub.env), le chiavi dell'Hub (hub_secrets.json, flask_secret_key, rclone.conf) e quello che somiglia a
# una password, a un token o a una chiave. Restano nomi degli utenti e indirizzi nei registri. Non cambia nulla.
# Lo lancia la console: il file va scritto in TAKIT_CONSEGNA e il suo nome in TAKIT_CONSEGNA_NOME.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_CONSEGNA:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=../servizi/comune.sh
source "$QUI/../servizi/comune.sh"
umask 077

NOME="icaro-diagnosi-$(date +%Y%m%d-%H%M%S)"
LAVORO=$(mktemp -d) || { echo "ERRORE: impossibile preparare la cartella di lavoro."; exit 1; }
trap 'rm -rf "$LAVORO"' EXIT
F="$LAVORO/$NOME"
mkdir "$F" || { echo "ERRORE: impossibile preparare la cartella di lavoro."; exit 1; }

# file, secondi, comando...: l'uscita del comando (anche gli errori) in fondo al file. Ogni comando ha un tempo
# massimo: un pezzo che non risponde non ferma il resto.
raccogli() {
  local file=$1 secondi=$2 codice
  shift 2
  timeout "$secondi" "$@" < /dev/null >> "$F/$file" 2>&1
  codice=$?
  if [ "$codice" -ne 0 ]; then
    printf '(finito con codice %s%s)\n' "$codice" "$([ "$codice" -eq 124 ] && echo ": tempo scaduto")" >> "$F/$file"
  fi
  return 0
}
# percorso dell'Hub, file: la risposta, oppure il motivo per cui non c'e'. Esce con 0 solo se l'Hub ha risposto 200.
chiedi() {
  PORTA="$PORTA" PERCORSO="$1" timeout 20 python3 -I - > "$F/$2" 2>&1 <<'PY'
import os, sys, urllib.error, urllib.request
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}{os.environ['PERCORSO']}", timeout=10) as r:
        sys.stdout.write(r.read(2_000_000).decode("utf-8", "replace"))
except urllib.error.HTTPError as e:
    sys.stdout.write(f"risposta {e.code}: " + e.read(20_000).decode("utf-8", "replace"))
    sys.exit(2)
except Exception as e:  # noqa: BLE001 - qualunque motivo va scritto nel file
    sys.stdout.write(f"nessuna risposta: {e}")
    sys.exit(1)
PY
}
VERSIONE_STACK=$(sed -n 's/^VERSIONE = "\(.*\)"$/\1/p' "${TAKIT_RADICE:-$QUI/../../..}/console/takit_console.py" 2>/dev/null)
VERSIONE_HUB=$(head -n 1 "$IN_USO" 2>/dev/null)

echo "== Raccolta"
echo "  impostazioni dell'Hub, senza segreti..."
# Le variabili del programma dell'Hub come le vede Docker (quelle del file dei servizi, di login.env e di hub.env): e'
# il .env del pacchetto. Come nello script del gestore, i valori con PASSWORD, SECRET, TOKEN o KEY nel nome diventano
# ***; restano i percorsi dentro il contenitore (/home/pi/...: il certificato TAK, il file delle chiavi dell'Hub), che
# sono solo nomi di file.
{
  echo "# Variabili del contenitore $API (al posto del .env del pacchetto), dal file dei servizi dello stack, login.env e hub.env"
  timeout 20 "$D" inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$API" 2>&1 | grep -v '^$' \
    | sed -E '/^[A-Za-z0-9_]+=\/home\/pi\//!s/^([A-Za-z0-9_]*(PASSWORD|PASSWD|SECRET|TOKEN|KEY|CREDENTIAL)[A-Za-z0-9_]*)=.+/\1=***/I'
} > "$F/env-senza-segreti.txt"

echo "  server e Docker..."
for c in "uname -a" "cat /etc/os-release" "free -h" "df -h"; do
  echo "\$ $c" >> "$F/sistema.txt"
  # shellcheck disable=SC2086
  raccogli sistema.txt 20 $c
  echo >> "$F/sistema.txt"
done
raccogli docker.txt 20 "$D" version
echo >> "$F/docker.txt"
raccogli docker.txt 20 "$D" compose version
echo >> "$F/docker.txt"
raccogli docker.txt 30 "$D" info

{
  echo "# File dei servizi del modulo hub-icaro dello stack (al posto di compose.takit.yml), senza interpolazione."
  echo "# TAKIT_DATI=$TAKIT_DATI"
  cat "$QUI/../servizi/compose.yaml"
} > "$F/compose-config.txt" 2>&1

echo "  contenitori e immagini..."
raccogli ps.txt 20 "$D" ps -a --filter "name=^takit-hub-icaro-" --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
echo >> "$F/ps.txt"
FERMI=()
for c in "$DB" "$API" "$LAVORATORE" "$PAGINE"; do
  raccogli ps.txt 20 "$D" inspect -f '{{.Name}} stato={{.State.Status}} avviato={{.State.StartedAt}} riavvii={{.RestartCount}} uscita={{.State.ExitCode}} memoria-finita={{.State.OOMKilled}}' "$c"
  acceso "$c" || FERMI+=("$c")
done
echo "Versione dell'Hub in uso (secondo lo stack): ${VERSIONE_HUB:-nessuna}" > "$F/immagini.txt"
for c in "$API" "$LAVORATORE" "$PAGINE" "$DB"; do
  immagine=$(timeout 20 "$D" inspect -f '{{.Config.Image}}' "$c" 2>/dev/null)
  printf '\n== %s: %s\n' "$c" "${immagine:-contenitore assente}" >> "$F/immagini.txt"
  [ -n "$immagine" ] || continue
  # (13/12/2026) niente "join" negli elenchi: in "image inspect -f" il Docker vero li passa come []interface {} e
  # rifiuta il modello (cosi' e' uscita vuota la prima diagnosi di takit lab)
  raccogli immagini.txt 20 "$D" image inspect -f 'id {{.Id}}
etichette {{range .RepoTags}}{{.}} {{end}}
impronte {{range .RepoDigests}}{{.}} {{end}}
versione dichiarata {{index .Config.Labels "org.opencontainers.image.version"}}
creata {{.Created}}
architettura {{.Architecture}}' "$immagine"
done

echo "  registri dei contenitori (ultime 500 righe)..."
# con i nomi dei servizi del pacchetto: api, worker, db, edge (telegram nello stack non c'e')
for coppia in "api:$API" "worker:$LAVORATORE" "db:$DB" "edge:$PAGINE"; do
  raccogli "log-${coppia%%:*}.txt" 30 "$D" logs --tail 500 --timestamps "${coppia#*:}"
done

echo "  stato dell'Hub e del collegamento con il TAK Server..."
RISPONDE=1
chiedi /api/health health.json || RISPONDE=0
chiedi /api/tak/status tak-status.json || true

echo "  cartelle..."
for coppia in "ICARO_DIR_DATABASE:database" "ICARO_DIR_DATI:dati" "ICARO_DIR_CARTE:carte" "ICARO_DIR_CACHE:cache" \
              "ICARO_DIR_BACKUP:backup-icaro" "ICARO_DIR_TAK:tak" "carte, icaro-tiles:carte/icaro-tiles" \
              "carte, icaro-tiles/local-topo:carte/icaro-tiles/local-topo" "carte, maps:carte/maps" "carte, www:carte/www" \
              "cache, icaro-meteo:cache/icaro-meteo"; do
  cartella="$CARTELLA/${coppia#*:}"
  echo "== ${coppia%%:*} ($cartella)" >> "$F/cartelle.txt"
  if [ -d "$cartella" ]; then
    timeout 20 ls -la "$cartella" 2>&1 | head -n 40 >> "$F/cartelle.txt"
  else
    echo "(non c'e')" >> "$F/cartelle.txt"
  fi
done

echo "  registri dei lavori del lavoratore..."
LAVORI="$CARTELLA/cache/icaro-meteo/cron-logs"
if [ -d "$LAVORI" ]; then
  mkdir "$F/log-lavori"
  # i 40 registri cambiati per ultimi, le loro ultime 200 righe
  while IFS= read -r file; do
    nome=$(basename "$file")
    tail -n 200 "$file" > "$F/log-lavori/${nome//[^A-Za-z0-9._-]/_}.txt" 2>&1
  done < <(find "$LAVORI" -maxdepth 1 -type f -printf '%T@ %p\n' 2>/dev/null | sort -rn | head -n 40 | cut -d' ' -f2-)
fi

echo "  controllo dello stack..."
raccogli controllo-dello-stack.txt 120 bash "$QUI/controlla.sh"

cat > "$F/LEGGIMI.txt" <<FINE
Diagnosi dell'Hub di ICARO installato da takit-stack (modulo hub-icaro), non dal pacchetto icaro-hub-stack.
Creata il $(date '+%d/%m/%Y alle %H:%M') dal pulsante "Diagnosi per il gestore di ICARO" della console dello stack
${VERSIONE_STACK:-?}, sul server ${TAKIT_DOMINIO:-?}. Versione dell'Hub in uso: ${VERSIONE_HUB:-nessuna}.

Gli stessi file di "bash icaro-setup.sh diagnosi". I valori segreti sono sostituiti da ***: quelli dello stack, del
login, delle chiavi dell'Hub (hub_secrets.json, flask_secret_key, rclone.conf) e cio' che somiglia a una password,
a un token o a una chiave.

Dove sono le cose, rispetto al pacchetto:
- servizi: db = $DB, api = $API (anche con il nome "api"), worker = $LAVORATORE,
  edge = $PAGINE (anche con il nome "edge"; sul server 127.0.0.1:$PORTA). Niente telegram.
- immagini: quelle del registro $REGISTRO, con il nome dello stack takit/hub-icaro-*:corrente (immagini.txt).
- cartelle (cartelle.txt): ICARO_DIR_DATABASE = $CARTELLA/database, ICARO_DIR_DATI = $CARTELLA/dati,
  ICARO_DIR_CARTE = $CARTELLA/carte, ICARO_DIR_CACHE = $CARTELLA/cache, ICARO_DIR_BACKUP = $CARTELLA/backup-icaro,
  ICARO_DIR_TAK = $CARTELLA/tak (il certificato TAK dell'Hub: client.pem, client.key, ca.pem).
- env-senza-segreti.txt: le variabili del contenitore api come le vede Docker (non c'e' un .env).
- compose-config.txt: il file dei servizi dello stack (moduli/hub-icaro/servizi/compose.yaml), al posto di
  compose.takit.yml.
- In piu': tak-status.json (/api/tak/status), controllo-dello-stack.txt (il pulsante "Controlla l'Hub di ICARO"
  della console) e log-lavori/ (le ultime 200 righe dei registri dei lavori del lavoratore, cron-logs).
FINE

echo "== Segreti"
# I valori segreti, da ogni posto in cui stanno, e i modi in cui un segreto compare in un registro: tutti sostituiti
# con ***. Poi una verifica: se un valore segreto e' rimasto da qualche parte, il file non si consegna.
if ! python3 -I - "$F" "$TAKIT_SEGRETI" "$CARTELLA" <<'PY'
import json, os, re, sys
cartella, file_dei_segreti, hub = sys.argv[1:4]
valori = set()
NOME_SEGRETO = re.compile(r"(?i)(pass|secret|token|key|credential)")


def da_file_env(percorso, tutti):
    try:
        with open(percorso, encoding="utf-8", errors="replace") as f:
            for riga in f:
                nome, uguale, valore = riga.rstrip("\n").partition("=")
                valore = valore.strip().strip('"').strip("'")
                if uguale and len(valore) >= 6 and (tutti or NOME_SEGRETO.search(nome)):
                    valori.add(valore)
    except OSError:
        pass


def dal_json(x):
    if isinstance(x, dict):
        for v in x.values():
            dal_json(v)
    elif isinstance(x, list):
        for v in x:
            dal_json(v)
    elif isinstance(x, str) and len(x) >= 8:
        valori.add(x)


da_file_env(file_dei_segreti, True)
for nome in ("login.env", "hub.env"):
    da_file_env(os.path.join(hub, nome), False)
try:
    with open(os.path.join(hub, "dati", "hub_secrets.json"), encoding="utf-8") as f:
        dal_json(json.load(f))
except (OSError, ValueError):
    pass
try:
    with open(os.path.join(hub, "dati", "flask_secret_key"), encoding="utf-8", errors="replace") as f:
        v = f.read().strip()
    if len(v) >= 8:
        valori.add(v)
except OSError:
    pass
try:
    with open(os.path.join(hub, "dati", "rclone.conf"), encoding="utf-8", errors="replace") as f:
        for riga in f:
            nome, uguale, valore = riga.partition("=")
            if uguale and len(valore.strip()) >= 12:
                valori.add(valore.strip())
                try:                  # token = {"access_token": "...", "refresh_token": "..."}: anche ogni valore da solo
                    dal_json(json.loads(valore))
                except ValueError:
                    pass
except OSError:
    pass

REGOLE = [
    # "chiave=valore" e "chiave: valore" con un nome da segreto (come nel rapporto per l'assistenza dello stack); non un
    # percorso dentro il contenitore (ICARO_HUB_SECRETS_FILE=/home/pi/...) ne' una variabile del file dei servizi
    (re.compile(r'(?i)((?:pass(?:word|phrase|wd|code|key)\w*|pass(?![a-z])\w*|credential\w*|secret\w*|token\w*)\s*[=:]\s*)'
                r'(?!/home/pi/|\$\{)("[^"\n]*"|\'[^\'\n]*\'|[^\s,;&]+)'), r"\1***"),
    # nei parametri di un indirizzo (?code=...&state=... del ritorno dal login, ?apikey=... di un servizio esterno)
    (re.compile(r"(?i)([?&;](?:api_?key|apikey|key|access_token|id_token|refresh_token|token|code|state|client_secret"
                r"|password|passwd|secret|sig|signature|auth)=)[^&\s\"'<>]+"), r"\1***"),
    (re.compile(r"(?i)(authorization\s*[:=]\s*(?:basic|bearer|token)?\s*)[A-Za-z0-9._~+/=-]{8,}"), r"\1***"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1***"),
    (re.compile(r"(?im)^(.*?\b(?:set-cookie|cookie)\s*[:=]\s*).+$"), r"\1***"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), "***"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), "***"),
    # dal registro di un database: "PASSWORD 'md5...'" e le impronte md5 delle password di PostgreSQL
    (re.compile(r"(?i)(password\s+)'[^'\n]*'"), r"\1***"),
    (re.compile(r"\bmd5[0-9a-f]{32}\b"), "***"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), "*** chiave tolta ***"),
]
in_ordine = sorted(valori, key=len, reverse=True)
file = [os.path.join(c, n) for c, _, nn in os.walk(cartella) for n in nn]
for percorso in file:
    # newline="": i "\r" restano come sono (letti come ritorni a capo, ogni barra di avanzamento diventava migliaia di
    # righe: ECMWF 3115 righe e 294 KB nella diagnosi di takit lab del 14/12/2026)
    with open(percorso, encoding="utf-8", errors="replace", newline="") as f:
        testo = f.read()
    if os.path.basename(os.path.dirname(percorso)) == "log-lavori":
        # una barra di avanzamento si riscrive con "\r" sulla stessa riga: resta l'ultimo stato, come sullo schermo
        testo = "\n".join(r.rstrip("\r").rsplit("\r", 1)[-1] for r in testo.split("\n"))
    for v in in_ordine:
        testo = testo.replace(v, "***")
    # il file dei servizi e' quello del repository dello stack: dentro non ci sono valori, solo i nomi delle variabili
    if os.path.basename(percorso) != "compose-config.txt":
        for regola, al_posto in REGOLE:
            testo = regola.sub(al_posto, testo)
    with open(percorso, "w", encoding="utf-8", newline="") as f:
        f.write(testo)
for percorso in file:
    with open(percorso, encoding="utf-8") as f:
        testo = f.read()
    if any(v in testo for v in in_ordine):
        sys.exit(f"un valore segreto e' rimasto in {os.path.relpath(percorso, cartella)}")
print(f"  {len(valori)} valori segreti cercati in {len(file)} file e sostituiti con ***")
PY
then
  echo "ERRORE: impossibile togliere i segreti dal file: non viene consegnato."
  exit 1
fi

if ! tar -C "$LAVORO" -czf "$LAVORO/$NOME.tgz" "$NOME" || ! mv "$LAVORO/$NOME.tgz" "$TAKIT_CONSEGNA"; then
  rm -f "$TAKIT_CONSEGNA"
  echo "ERRORE: impossibile preparare il file da scaricare."
  exit 1
fi
chmod 600 "$TAKIT_CONSEGNA"
[ -z "${TAKIT_CONSEGNA_NOME:-}" ] || printf '%s' "$NOME.tgz" > "$TAKIT_CONSEGNA_NOME"

echo
echo "== In breve"
echo "✔ File pronto: $NOME.tgz ($(( ($(stat -c %s "$TAKIT_CONSEGNA") + 1023) / 1024 )) KB), da scaricare e inviare al gestore di ICARO."
echo "  Password, chiavi e codici sono stati tolti; restano nomi degli utenti e indirizzi nei registri."
[ "$RISPONDE" = 1 ] || echo "! L'Hub non risponde: il file contiene comunque i registri dei contenitori."
[ "${#FERMI[@]}" -eq 0 ] || echo "! Contenitori non accesi: ${FERMI[*]}."
errori=$(cat "$F"/log-*.txt 2>/dev/null | grep -c "Traceback")
if [ "${errori:-0}" -eq 1 ]; then
  echo "! Nei registri dei contenitori c'è 1 errore di Python (Traceback): è nel file."
elif [ "${errori:-0}" -gt 1 ]; then
  echo "! Nei registri dei contenitori ci sono $errori errori di Python (Traceback): sono nel file."
fi
exit 0
