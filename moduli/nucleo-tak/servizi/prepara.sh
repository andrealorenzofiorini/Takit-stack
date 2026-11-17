#!/usr/bin/env bash
# Prepara il TAK Server prima dell'accensione: apre il pacchetto caricato, crea i certificati (una volta
# sola), scrive la configurazione e costruisce le due immagini. Lo lancia il motore, come amministratore.
# Si puo' rilanciare: quello che e' gia' fatto non viene rifatto.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_PACCHETTO:?}"
D=${TAKIT_DOCKER:-docker}
APERTO="$TAKIT_DATI/nucleo-tak/pacchetto-aperto"
FILES="$APERTO/tak/certs/files"
nome=$(basename "$TAKIT_PACCHETTO" .zip)
segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
PASS_DB=$(segreto TAK_DB_PASSWORD)
PASS_CERT=$(segreto TAK_CERT_PASSWORD)
[ -n "$PASS_DB" ] && [ -n "$PASS_CERT" ] || { echo "ERRORE: tra i segreti mancano quelli del TAK Server."; exit 1; }
REGISTRI="$TAKIT_DATI/nucleo-tak/costruzione"
mkdir -p "$REGISTRI"

# I file di costruzione del pacchetto sono scritti per BuildKit, il costruttore attuale di Docker. Con quello
# vecchio il database non nasce: dopo la riga "VOLUME" butta via quello che viene scritto in quella cartella,
# e "initdb" si ferma con "Operation not permitted" (visto in laboratorio il 17/11/2026). Su Ubuntu BuildKit
# arriva con il pacchetto "docker-buildx", che l'installazione mette da sola.
if ! "$D" buildx version >/dev/null 2>&1; then
  echo "ERRORE: su questo server manca il costruttore di immagini che il pacchetto del TAK Server richiede."
  echo "  Si mette una volta sola, dal terminale del server, con:  apt-get install -y docker-buildx"
  echo "  Poi si preme di nuovo Installa."
  exit 1
fi

# Costruisce un'immagine. Quello che Docker scrive (migliaia di righe) finisce in un file; sullo schermo
# arriva solo se va male, e solo la fine, che e' dove sta scritto il motivo.
costruzione() {   # nome del registro, poi gli argomenti di "docker build"
  local registro="$REGISTRI/$1.log"; shift
  if ! DOCKER_BUILDKIT=1 "$D" build --progress=plain "$@" > "$registro" 2>&1; then
    echo "ERRORE: la costruzione non e' riuscita. Ultime righe (il resto e' in $registro):"
    tail -n 45 "$registro" | sed -e "s/$PASS_CERT/•••/g" -e "s/$PASS_DB/•••/g"
    exit 1
  fi
}

echo "== Pacchetto"
if [ -d "$APERTO" ] && [ "$(cat "$APERTO/.pacchetto" 2>/dev/null)" != "$nome" ]; then
  echo "ERRORE: il TAK Server e' gia' stato preparato con un altro pacchetto ($(cat "$APERTO/.pacchetto" 2>/dev/null))."
  echo "  Passare a un pacchetto nuovo conservando certificati e dati non e' ancora previsto."
  exit 1
fi
if [ ! -d "$APERTO" ]; then
  rm -rf "$APERTO.nuovo"
  python3 - "$TAKIT_PACCHETTO" "$APERTO.nuovo" <<'PY'
import os, sys, zipfile
sorgente, destinazione = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(sorgente) as z:
    nomi = z.namelist()
    cima = {n.split("/")[0] for n in nomi}
    taglio = len(cima.pop()) + 1 if len(cima) == 1 else 0      # di solito tutto sta in una cartella sola
    radice = os.path.realpath(destinazione)
    for voce in z.infolist():
        dentro = voce.filename[taglio:]
        if not dentro:
            continue
        arrivo = os.path.realpath(os.path.join(radice, dentro))
        if not arrivo.startswith(radice + os.sep):
            sys.exit("ERRORE: il pacchetto contiene un percorso che esce dalla sua cartella")
        if voce.is_dir():
            os.makedirs(arrivo, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(arrivo), exist_ok=True)
        with z.open(voce) as da, open(arrivo, "wb") as a:
            while True:
                pezzo = da.read(1 << 20)
                if not pezzo:
                    break
                a.write(pezzo)
PY
  echo "$nome" > "$APERTO.nuovo/.pacchetto"
  mv "$APERTO.nuovo" "$APERTO"
  echo "  ✔ pacchetto $nome aperto"
else
  echo "  ✔ pacchetto $nome gia' aperto"
fi
cd "$APERTO"
find tak docker -type f -name "*.sh" -exec chmod u+rx {} +

echo "== Certificati"
if [ -s "$FILES/takserver.jks" ] && [ -s "$FILES/admin.p12" ]; then
  echo "  ✔ ci sono gia': non vengono rifatti"
else
  # Il paese nei certificati: il pacchetto lo lascia fisso a US in questo file, che va adattato a mano
  sed -i 's/^COUNTRY=US$/COUNTRY='"${TAKIT_CERT_PAESE:-IT}"'/' tak/certs/cert-metadata.sh
  echo "  costruisco il contenitore che crea i certificati (qualche minuto)..."
  costruzione certificati -t takit/tak-ca:corrente -f docker/Dockerfile.ca \
    --build-arg ARG_CA_NAME="${TAKIT_CERT_AUTORITA:-takit-ca}" --build-arg ARG_STATE="${TAKIT_CERT_REGIONE:-IT}" \
    --build-arg ARG_CITY="${TAKIT_CERT_CITTA:-takit}" --build-arg ARG_ORGANIZATIONAL_UNIT="${TAKIT_CERT_UNITA:-takit}" .
  "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
  # la password dei certificati passa dall'ambiente, non dalla riga di comando
  CAPASS="$PASS_CERT" "$D" run -d --name takit-tak-ca -e CAPASS takit/tak-ca:corrente >/dev/null
  pronti=""
  for _ in $(seq 1 60); do
    if "$D" exec takit-tak-ca test -s /tak/certs/files/admin.p12 2>/dev/null; then pronti=si; break; fi
    if [ "$("$D" inspect -f '{{.State.Running}}' takit-tak-ca 2>/dev/null)" != "true" ]; then break; fi
    sleep 3
  done
  if [ -z "$pronti" ]; then
    echo "ERRORE: i certificati non sono stati creati. Ultime righe del contenitore:"
    "$D" logs --tail 20 takit-tak-ca 2>&1 | sed "s/$PASS_CERT/•••/g" || true
    "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
    exit 1
  fi
  sleep 3
  mkdir -p "$FILES"
  "$D" cp takit-tak-ca:/tak/certs/files/. "$FILES/"
  "$D" rm -f takit-tak-ca >/dev/null
  echo "  ✔ autorita' e certificati creati (server, amministratore, un utente di prova)"
fi

echo "== Configurazione"
[ -f tak/CoreConfig.xml ] || cp tak/CoreConfig.example.xml tak/CoreConfig.xml
PASS_DB="$PASS_DB" PASS_CERT="$PASS_CERT" python3 - tak/CoreConfig.xml <<'PY'
import os, re, sys
percorso = sys.argv[1]
testo = open(percorso, encoding="utf-8").read()
db, cert = os.environ["PASS_DB"], os.environ["PASS_CERT"]
nuovo, quante = re.subn(r'(<connection\s[^>]*?password=")[^"]*(")', lambda m: m.group(1) + db + m.group(2), testo, count=1)
if quante != 1:
    sys.exit("ERRORE: nella configurazione non trovo il collegamento al database")
nuovo = nuovo.replace("atakatak", cert)      # la password di fabbrica dei certificati, ovunque compaia
if nuovo != testo:
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(nuovo)
PY
echo "  ✔ password del database e dei certificati scritte nella configurazione"

# Gli stessi permessi che da' il file di costruzione: dentro il contenitore lavora l'utente "tak" (1001).
# La cartella dei registri deve esistere prima dell'avvio: il server ci scrive dal primo istante.
mkdir -p tak/logs
find tak -type d -exec chmod u+rwx {} +
find tak -type f -exec chmod u+rw {} +
find tak -type f -name "*.sh" -exec chmod u+rx {} +
if [ "$(id -u)" -eq 0 ]; then chown -R 1001:0 tak; fi

echo "== Immagini"
costruisci() {   # nome dell'immagine, file di costruzione, descrizione
  if "$D" image inspect "$1:$nome" >/dev/null 2>&1; then
    echo "  ✔ $3: gia' costruita"
  else
    echo "  costruisco $3 (puo' volerci una decina di minuti)..."
    costruzione "$(basename "$1")" -t "$1:$nome" -f "$2" .
    echo "  ✔ $3: costruita"
  fi
  "$D" tag "$1:$nome" "$1:corrente"
}
costruisci takit/tak-db docker/Dockerfile.hardened-takserver-db "il database"
costruisci takit/takserver docker/Dockerfile.hardened-takserver "il TAK Server"
