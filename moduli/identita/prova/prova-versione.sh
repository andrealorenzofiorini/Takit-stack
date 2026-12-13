#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova di Authentik con lo stack (23/11/2026).
#
# Leggero (parte da solo dopo il controllo degli aggiornamenti): non scarica e non accende nulla, applica le regole di
# Authentik.
#   - Le correzioni di una versione principale (2026.8.6, 2026.8.7...) contengono solo riparazioni: quelle della
#     principale in uso, o di una che chi cura lo stack ha gia' verificato, sono compatibili.
#   - Si sale una versione principale alla volta (2026.8 -> 2026.11 -> 2027.2): saltarne una non e' compatibile.
#     Quali principali sono uscite lo dice l'elenco dei rilasci su GitHub, non un calendario.
#   - Una versione principale nuova puo' cambiare quello che lo stack usa: le regole non bastano. Esce con 4, "da
#     verificare": il server la prova da solo su una copia, di notte e solo se e' libero (o a mano, "Prova su una
#     copia"). Cosi' non dipende da nessuno (Andrea, 23/11: "Il server deve essere autonomo").
#
# A fondo (TAKIT_PROVA_A_FONDO=1: di notte da solo, o a mano). Il login in uso non viene toccato: si accende la
# versione nuova con una COPIA del suo database, su una rete chiusa (compose.yaml, qui accanto), e le si fanno le
# domande che lo stack fa al login:
#   - parte, anche dopo aver aggiornato la copia del database alla sua forma;
#   - applica i file che lo stack le scrive (le pagine protette, l'elenco LDAP, la chiave della gestione);
#   - la chiave della gestione e' ancora di un amministratore (e' quella del portale);
#   - nelle impostazioni c'e' l'indirizzo pubblico del login (dalla 2026.11 senza non parte);
#   - l'elenco LDAP risponde all'utente di servizio come al TAK Server, e dalla sua memoria (misurato, dal 9/12).
# Usa circa 1,6 GB di memoria per qualche decina di minuti: per questo di notte parte solo con il server libero.
#
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 4 se e' da verificare, 3 se il controllo non si e' potuto
# fare. Il motivo, in una riga, in $TAKIT_PROVA/esito.txt. La copia la spegne e la cancella il motore, comunque vada.
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
D=${TAKIT_DOCKER:-docker}
V=$TAKIT_VERSIONE_DA_PROVARE
IN_USO=${TAKIT_VERSIONE_IN_USO:-}
A_FONDO=${TAKIT_PROVA_A_FONDO:-}

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== Authentik $V con lo stack (in uso la ${IN_USO:-?})"

# --- le regole: STESSA (correzione della principale in uso), VERIFICATA (correzione di una principale gia' verificata),
# SALTO <principale> (ne salta una uscita nel frattempo), NUOVA (la principale dopo quella in uso), NONSO <perche'>
regola=$(TAKIT_GITHUB="${TAKIT_GITHUB:-https://api.github.com}" python3 -I - "$IN_USO" "${TAKIT_VERSIONE_PROVATA:-}" "$V" <<'PY'
import json, os, re, sys, urllib.request
def principale(v):
    p = v.split(".")
    return int(p[0]), int(p[1])
try:
    in_uso, nuova = principale(sys.argv[1]), principale(sys.argv[3])
except (ValueError, IndexError):
    print("NONSO numeri di versione non interpretabili"); raise SystemExit
try:
    provata = principale(sys.argv[2])
except (ValueError, IndexError):
    provata = None
if nuova == in_uso:
    print("STESSA %d.%d" % nuova); raise SystemExit
# le principali uscite tra quella in uso e quella nuova: dall'elenco dei rilasci, non da un calendario (Authentik e'
# passato da una ogni due mesi a una ogni tre)
try:
    richiesta = urllib.request.Request(os.environ["TAKIT_GITHUB"] + "/repos/goauthentik/authentik/releases?per_page=100",
                                       headers={"User-Agent": "takit-stack", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(richiesta, timeout=20) as r:
        rilasci = json.loads(r.read(16 << 20).decode("utf-8"))
except Exception as e:  # noqa: BLE001
    print("NONSO elenco dei rilasci di Authentik non leggibile (%s)" % type(e).__name__); raise SystemExit
uscite = set()
for x in rilasci if isinstance(rilasci, list) else []:
    m = re.match(r"^version/(\d+)\.(\d+)\.\d+$", str((x or {}).get("tag_name", "")))
    if m and not x.get("draft") and not x.get("prerelease"):
        uscite.add((int(m.group(1)), int(m.group(2))))
in_mezzo = sorted(p for p in uscite if in_uso < p < nuova)
if in_mezzo:
    print("SALTO %d.%d" % in_mezzo[0])
elif provata == nuova:
    print("VERIFICATA %d.%d" % nuova)
else:
    print("NUOVA %d.%d" % nuova)
PY
) || regola="NONSO le regole non si sono potute applicare"
case "$regola" in
  SALTO\ *)
    esito 1 "dalla $IN_USO alla $V verrebbe saltata la ${regola#SALTO }: Authentik si aggiorna una versione principale alla volta" ;;
  STESSA\ *)
    [ "$A_FONDO" = 1 ] || esito 0 "correzione della ${regola#STESSA } in uso: le correzioni di Authentik contengono solo riparazioni" ;;
  VERIFICATA\ *)
    [ "$A_FONDO" = 1 ] || esito 0 "la versione principale ${regola#VERIFICATA } è già stata verificata dai manutentori dello stack e questa è una sua correzione" ;;
  NUOVA\ *)
    [ "$A_FONDO" = 1 ] || esito 4 "è una nuova versione principale: può modificare le funzioni usate dallo stack" ;;
  *) esito 3 "${regola#NONSO }" ;;
esac

# --- a fondo: la versione nuova su una copia del login
: "${TAKIT_PROVA_PROGETTO:?}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_MOTORE:?}"
export IDENTITA_VERSIONE="$V" TAKIT_PROVA TAKIT_DOMINIO TAKIT_MOTORE
DB_VERO=takit-identita-db-1
DB="$TAKIT_PROVA_PROGETTO-identita-db-1"
SERVER="$TAKIT_PROVA_PROGETTO-identita-server-1"
ATTESA_AVVIO=${TAKIT_PROVA_ATTESA_AVVIO:-1200}      # la prima partenza aggiorna la copia del database: puo' volerci
ATTESA_FILE=${TAKIT_PROVA_ATTESA_FILE:-600}
ATTESA_ELENCO=${TAKIT_PROVA_ATTESA_ELENCO:-300}
PAUSA=${TAKIT_PROVA_PAUSA:-10}

copia() { "$D" compose --project-name "$TAKIT_PROVA_PROGETTO" --project-directory "$QUI" --env-file "$TAKIT_SEGRETI" \
            -f "$QUI/compose.yaml" "$@"; }
segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
# un programma Python dentro la copia (quello di Authentik), letto da stdin
python_nella_copia() {
  "$D" exec -i "$@" "$SERVER" sh -c 'for p in /ak-root/.venv/bin/python /ak-root/venv/bin/python python3 python; do
      if command -v "$p" >/dev/null 2>&1; then exec "$p" -; fi
    done
    echo "ASPETTA python non trovato nel contenitore di Authentik"; exit 3'
}
ultima_riga_di_errore() {
  "$D" logs --tail 60 "$SERVER" 2>&1 | grep -iE "error|exception|fatal|required" | tail -n 1 | cut -c1-180
}

echo "== Authentik $V su una copia del login di questo server"

# --- le immagini
echo "  download delle immagini della $V..."
copia pull -q identita-server identita-ldap > "$TAKIT_PROVA/scarico.log" 2>&1 \
  || esito 3 "impossibile scaricare le immagini di Authentik $V: forse non sono ancora pubblicate"

# --- la copia del database
echo "  copia del database del login..."
mkdir -p "$TAKIT_PROVA/database" "$TAKIT_PROVA/media" "$TAKIT_PROVA/certs"
"$D" exec "$DB_VERO" pg_dump -U authentik authentik > "$TAKIT_PROVA/authentik.sql" 2>/dev/null && [ -s "$TAKIT_PROVA/authentik.sql" ] \
  || esito 3 "impossibile copiare il database del login in uso (risponde?)"
copia up -d identita-db > "$TAKIT_PROVA/avvio.log" 2>&1 || esito 3 "la copia del database non si avvia"
# (10/12/2026) "Pronto" si chiede dalla rete (-h 127.0.0.1), non dalla porta interna: un database nuovo, mentre si
# prepara, accende per qualche secondo un PostgreSQL provvisorio che risponde solo dalla porta interna e poi si
# ferma. Chiedendo da li' la copia risultava pronta in quel momento, il caricamento partiva e il PostgreSQL
# provvisorio gli si spegneva sotto: "la copia del database non si carica", una volta ogni tanto (laboratorio
# automatico, giro 48635940307). Dalla rete risponde solo quello definitivo.
pronto=""
for _ in $(seq 1 60); do
  if "$D" exec "$DB" pg_isready -q -h 127.0.0.1 -U authentik -d authentik >/dev/null 2>&1; then pronto=1; break; fi
  sleep 2
done
[ -n "$pronto" ] || esito 3 "la copia del database non risponde"
if ! "$D" exec -i "$DB" psql -q -v ON_ERROR_STOP=1 -U authentik -d authentik < "$TAKIT_PROVA/authentik.sql" > "$TAKIT_PROVA/carico.log" 2>&1; then
  # perche', senza i dati: solo le righe che dicono l'errore (non quelle "CONTEXT", che riportano il contenuto)
  grep -E "ERROR:|FATAL:|server closed|could not connect" "$TAKIT_PROVA/carico.log" 2>/dev/null | head -n 3 | cut -c1-200 | sed 's/^/    /'
  esito 3 "impossibile caricare la copia del database"
fi
rm -f "$TAKIT_PROVA/authentik.sql"

# --- la versione nuova, sulla copia
echo "  avvio di Authentik $V sulla copia (il primo avvio aggiorna il database: qualche minuto)..."
copia up -d identita-server identita-worker identita-ldap >> "$TAKIT_PROVA/avvio.log" 2>&1 \
  || esito 3 "Docker non riesce ad avviare la copia di Authentik $V"
inizio=$SECONDS
while :; do
  if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then
    riga=$(ultima_riga_di_errore)
    esito 1 "Authentik $V non si avvia con i dati di questo server${riga:+: $riga}"
  fi
  if python_nella_copia >/dev/null 2>&1 <<'PY'
import urllib.request
urllib.request.urlopen("http://localhost:9000/-/health/ready/", timeout=5)
PY
  then break; fi
  if [ $((SECONDS - inizio)) -ge "$ATTESA_AVVIO" ]; then
    riga=$(ultima_riga_di_errore)
    esito 1 "Authentik $V non è pronto dopo $((ATTESA_AVVIO / 60)) minuti${riga:+: $riga}"
  fi
  sleep "$PAUSA"
done
echo "  ✔ Authentik $V avviato sulla copia"

# --- le domande dello stack
riga=$(CHIAVE="$(segreto IDENTITA_TOKEN_GESTIONE)" ATTESO="https://authentik.$TAKIT_DOMINIO" ATTESA="$ATTESA_FILE" \
         python_nella_copia -e CHIAVE -e ATTESO -e ATTESA < "$QUI/controlla.py" 2>/dev/null | tail -n 1)
case "$riga" in
  OK) echo "  ✔ applica i file dello stack; chiave della gestione, indirizzo pubblico ed elenco corretti" ;;
  NO\ *) esito 1 "Authentik $V: ${riga#NO }" ;;
  *) motivo=${riga#ASPETTA }
     esito 3 "la copia di Authentik $V non ha risposto alle domande dello stack (${motivo:-nessuna risposta})" ;;
esac

# --- l'elenco, con l'utente di servizio, come il TAK Server
echo "  prova dell'elenco LDAP della $V con l'utente di servizio..."
inizio=$SECONDS
while :; do
  detto=$(P="$(segreto LDAP_SERVIZIO_PASSWORD)" python_nella_copia -e P < "$QUI/../servizi/elenco/prova.py" 2>/dev/null)
  elenco=$(printf '%s\n' "$detto" | tail -n 1)
  case "$elenco" in PRONTO\ *) break ;; esac
  if [ $((SECONDS - inizio)) -ge "$ATTESA_ELENCO" ]; then
    esito 1 "l'elenco LDAP di Authentik $V non risponde all'utente di servizio come al TAK Server (${elenco:-nessuna risposta})"
  fi
  sleep "$PAUSA"
done
echo "  ✔ l'elenco risponde: ${elenco#PRONTO }"
# (9/12/2026) risponde anche dalla sua memoria? L'impostazione non basta a saperlo: la 2026.11 l'ha lasciata com'era e
# ha cambiato quando la memoria si usa. Qui si guarda il tempo di un controllo rifatto, misurato dalla prova (TEMPO).
millesimi=$(printf '%s\n' "$detto" | sed -n 's/^TEMPO \([0-9]\{1,7\}\)$/\1/p' | tail -n 1)
if [ -n "$millesimi" ]; then
  if [ "$millesimi" -gt "${TAKIT_ELENCO_MEMORIA_MS:-150}" ]; then
    esito 1 "con Authentik $V l'elenco LDAP non risponde dalla sua memoria (un controllo ripetuto dura $millesimi millesimi di secondo): con il TAK Server acceso il login andrebbe in sovraccarico"
  fi
  echo "  ✔ l'elenco risponde dalla sua memoria (un controllo ripetuto: $millesimi millesimi di secondo)"
fi
esito 0 "Authentik $V si avvia con una copia dei dati di questo server ed esegue tutte le operazioni richieste dallo stack"
