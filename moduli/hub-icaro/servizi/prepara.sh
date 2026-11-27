#!/usr/bin/env bash
# Prima dell'accensione: scarica dal repository del gestore la versione di ICARO da installare (con la chiave di sola
# lettura di questo server), controlla che sia fatta come questo stack la conosce, costruisce le tre immagini,
# prepara le cartelle e collega l'Hub al login unico. Lo lancia il motore. Si puo' rilanciare: quello che e' gia' a
# posto non viene rifatto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_IMPIANTO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"
[ -n "$PASS_DB" ] || { echo "ERRORE: tra i segreti manca quello del database dell'Hub. Premi di nuovo \"Installa\": lo crea il motore."; exit 1; }
V=${TAKIT_RISPOSTA_VERSIONE:-}
V=${V#v}
if ! [[ $V =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "ERRORE: la versione di ICARO va scritta come tre numeri, per esempio 0.2.0 (ho letto \"$V\")."
  echo "  E' quella che il gestore di ICARO ha pubblicato per il server. Correggila con \"Cambia i dati\" e riprova."
  exit 1
fi
RUOLO=${TAKIT_RISPOSTA_RUOLO:-user}
umask 077
mkdir -p "$CARTELLA" "$SORGENTE" "$REGISTRI" "$(dirname "$CHIAVE")"
chmod 700 "$CARTELLA"

# ---------------------------------------------------------------------------------------------------
echo "== Chiave per scaricare ICARO"
if [ ! -s "$CHIAVE" ] || [ ! -s "$CHIAVE.pub" ]; then
  command -v ssh-keygen >/dev/null 2>&1 || { echo "ERRORE: su questo server manca ssh-keygen."; exit 1; }
  rm -f "$CHIAVE" "$CHIAVE.pub"
  ssh-keygen -q -t ed25519 -N "" -C "takit-hub-icaro@$TAKIT_DOMINIO" -f "$CHIAVE" || { echo "ERRORE: non riesco a creare la chiave."; exit 1; }
  echo "  ✔ creata la chiave di questo server: serve solo a leggere il repository di ICARO"
else
  echo "  ✔ la chiave di questo server c'e' gia'"
fi
PUBBLICA=$(cut -d' ' -f1,2 "$CHIAVE.pub")
come_dare_la_chiave() {
  echo "  Il repository di ICARO e' privato. Manda al gestore di ICARO questa riga (non e' un segreto):"
  echo
  echo "    $PUBBLICA takit-hub-icaro@$TAKIT_DOMINIO"
  echo
  echo "  Lui la aggiunge in GitHub, nel repository di ICARO: Settings, Deploy keys, Add deploy key, SENZA \"Allow write"
  echo "  access\". Quando l'ha fatto, premi di nuovo \"Installa\"."
}

# ---------------------------------------------------------------------------------------------------
echo "== Codice di ICARO"
if [ -s "$SORGENTE/$V/deploy/docker/Dockerfile.api" ] && [ -s "$SORGENTE/$V.commit" ]; then
  echo "  ✔ versione $V: gia' scaricata"
else
  command -v git >/dev/null 2>&1 || { echo "ERRORE: su questo server manca git."; exit 1; }
  echo "  scarico la versione $V (etichetta v$V) dal repository del gestore..."
  rm -rf "$SORGENTE/$V.nuovo"
  # GitHub si riconosce dalla sua chiave pubblica, scritta in servizi/github-chiavi.txt: niente domande, niente fiducia
  # al primo colpo. La chiave usata e' solo quella di questo modulo.
  export GIT_SSH_COMMAND="ssh -i $CHIAVE -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$QUI/github-chiavi.txt -o ConnectTimeout=20"
  if ! (umask 022; git -c advice.detachedHead=false clone --quiet --depth 1 --branch "v$V" "$PROGETTO" "$SORGENTE/$V.nuovo") \
       > "$REGISTRI/scarico-$V.log" 2>&1; then
    rm -rf "$SORGENTE/$V.nuovo"
    if grep -qiE "permission denied|repository not found|could not read from remote" "$REGISTRI/scarico-$V.log"; then
      if grep -qiE "remote branch .* not found|not found in upstream" "$REGISTRI/scarico-$V.log"; then
        echo "ERRORE: nel repository di ICARO non c'e' la versione $V (etichetta v$V). Chiedi al gestore il numero giusto"
        echo "  e correggilo con \"Cambia i dati\"."
      else
        echo "ERRORE: GitHub non lascia leggere il repository di ICARO a questo server."
        come_dare_la_chiave
      fi
    elif grep -qiE "remote branch .* not found|not found in upstream" "$REGISTRI/scarico-$V.log"; then
      echo "ERRORE: nel repository di ICARO non c'e' la versione $V (etichetta v$V). Chiedi al gestore il numero giusto"
      echo "  e correggilo con \"Cambia i dati\"."
    else
      echo "ERRORE: non riesco a scaricare la versione $V di ICARO. Ultime righe:"
      tail -n 6 "$REGISTRI/scarico-$V.log" | cut -c1-220
    fi
    exit 1
  fi
  codice=$(git -C "$SORGENTE/$V.nuovo" rev-parse HEAD 2>/dev/null) || codice=""
  # Un'etichetta si puo' spostare; il codice no. Si confronta con quello annotato la prima volta.
  atteso=$(cat "$SORGENTE/$V.commit" 2>/dev/null || true)
  if [ -z "$codice" ] || { [ -n "$atteso" ] && [ "$atteso" != "$codice" ]; }; then
    echo "ERRORE: il codice scaricato per la versione $V non e' quello scaricato la prima volta."
    echo "  allora:  ${atteso:-?}"
    echo "  adesso:  ${codice:-?}"
    echo "  Non lo installo: qualcuno ha spostato l'etichetta v$V. Va chiesto al gestore di ICARO."
    rm -rf "$SORGENTE/$V.nuovo"
    exit 1
  fi
  for f in deploy/docker/Dockerfile.api deploy/docker/Dockerfile.edge deploy/docker/compose.takit.yml icaro-app-hems.py; do
    if [ ! -s "$SORGENTE/$V.nuovo/$f" ]; then
      echo "ERRORE: quello che ho scaricato non ha il pacchetto per il server (manca $f): la versione $V non si puo' installare qui."
      rm -rf "$SORGENTE/$V.nuovo"
      exit 1
    fi
  done
  rm -rf "$SORGENTE/$V.nuovo/.git" "$SORGENTE/$V"
  mv "$SORGENTE/$V.nuovo" "$SORGENTE/$V"
  printf '%s\n' "$codice" > "$SORGENTE/$V.commit"
  echo "  ✔ versione $V scaricata (codice ${codice:0:12})"
fi
scritta=$(tr -d ' \n\r' < "$SORGENTE/$V/VERSION" 2>/dev/null | cut -c1-40) || scritta=""
[ "$scritta" = "$V" ] || echo "  ! Dentro il codice la versione scritta e' \"${scritta:-niente}\", non $V: da dire al gestore di ICARO (non blocca)."
# Il file dei servizi di questo modulo ricalca quello di ICARO. Se questa versione ne porta uno diverso, l'Hub si
# accende in un altro modo e accenderlo alla vecchia maniera puo' lasciarlo a meta'.
impronta=$(sha256sum "$SORGENTE/$V/deploy/docker/compose.takit.yml" | cut -d' ' -f1)
if ! grep -qx "$impronta" "${TAKIT_HUB_ICARO_CONOSCIUTI:-$QUI/servizi-conosciuti.txt}"; then
  echo "ERRORE: la versione $V di ICARO si accende in un modo che questo stack non ha ancora letto (il suo file dei"
  echo "  servizi e' cambiato). Non la installo: prima va aggiornato lo stack. L'Hub resta com'e'."
  echo "  Manda questa riga a chi cura lo stack: compose.takit.yml $impronta"
  exit 1
fi
echo "  ✔ il pacchetto per il server e' fatto come questo stack lo conosce"

# ---------------------------------------------------------------------------------------------------
echo "== Immagini"
codice=$(cat "$SORGENTE/$V.commit")
if ! "$D" buildx version >/dev/null 2>&1; then
  echo "ERRORE: su questo server manca il costruttore di immagini. Si mette una volta sola, dal terminale: apt-get install -y docker-buildx"
  exit 1
fi
costruisci() {   # nome, file, [bersaglio]
  local nome=$1 file=$2 bersaglio=${3:-} in_piu=()
  if "$D" image inspect "takit/hub-icaro-$nome:$V" >/dev/null 2>&1; then
    echo "  ✔ $nome, versione $V: gia' costruita"
    return 0
  fi
  [ -z "$bersaglio" ] || in_piu=(--target "$bersaglio")
  echo "  costruisco $nome (la prima volta puo' volerci un quarto d'ora)..."
  if ! DOCKER_BUILDKIT=1 "$D" build --progress=plain -f "$SORGENTE/$V/deploy/docker/$file" "${in_piu[@]}" \
         --build-arg "ICARO_VERSION=$V" --label "org.takit.codice=$codice" -t "takit/hub-icaro-$nome:$V" "$SORGENTE/$V" \
         > "$REGISTRI/immagine-$nome-$V.log" 2>&1; then
    echo "ERRORE: la costruzione di $nome non e' riuscita. Ultime righe (il resto e' in $REGISTRI/immagine-$nome-$V.log):"
    tail -n 40 "$REGISTRI/immagine-$nome-$V.log" | cut -c1-240 | nascondi
    return 1
  fi
  echo "  ✔ $nome, versione $V: costruita"
}
costruisci api Dockerfile.api api || exit 1
costruisci worker Dockerfile.api worker || exit 1
costruisci edge Dockerfile.edge || exit 1

# ---------------------------------------------------------------------------------------------------
# Si sta passando a un'altra versione con l'Hub gia' in uso: prima si mette da parte il suo database (senza carte).
in_uso=$(cat "$IN_USO" 2>/dev/null || true)
if [ -n "$in_uso" ] && [ "$in_uso" != "$V" ]; then
  echo "== Copia prima di cambiare versione (dalla $in_uso alla $V)"
  if acceso "$DB"; then
    PRIMA="$CARTELLA/prima-di-aggiornare"
    mkdir -p "$PRIMA"
    copia="$PRIMA/icaro-$in_uso-$(date +%Y%m%d-%H%M%S).sql"
    if "$D" exec "$DB" pg_dump -U icaro_user "${FUORI_DAL_BACKUP[@]}" icaro_gis > "$copia" 2>/dev/null && [ -s "$copia" ]; then
      gzip -f "$copia"
      echo "  ✔ database della versione $in_uso messo da parte in $PRIMA (senza le carte importate)"
      ls -1t "$PRIMA"/icaro-*.sql.gz 2>/dev/null | tail -n +4 | while IFS= read -r vecchia; do rm -f "$vecchia"; done
    else
      rm -f "$copia"
      echo "ERRORE: non riesco a mettere da parte il database dell'Hub: non cambio versione."
      exit 1
    fi
  else
    echo "  - il database dell'Hub non e' acceso: non c'e' niente da mettere da parte"
  fi
fi
for nome in api worker edge; do
  "$D" tag "takit/hub-icaro-$nome:$V" "takit/hub-icaro-$nome:corrente" || { echo "ERRORE: non riesco a mettere in uso l'immagine $nome."; exit 1; }
done
# Le immagini "corrente" e il file del login sono cambiati: all'accensione Docker Compose se ne accorge e rifa' da
# solo i contenitori che li usano.
printf '%s\n' "$V" > "$IN_USO"

# ---------------------------------------------------------------------------------------------------
echo "== Cartelle"
# I contenitori di ICARO girano come utente 1000: le loro cartelle sono sue. Quella del database la prepara PostGIS.
mkdir -p "$CARTELLA/database" "$CARTELLA/dati" "$CARTELLA/tak-vuota" \
         "$CARTELLA/carte/icaro-tiles" "$CARTELLA/carte/dem_data" "$CARTELLA/carte/www" \
         "$CARTELLA/cache/icaro-meteo/grib-tmp" "$CARTELLA/cache/www-meteo/gfs" "$CARTELLA/cache/www-meteo/openmeteo" "$CARTELLA/cache/www-meteo/snow"
chmod 700 "$CARTELLA/dati"
chmod 755 "$CARTELLA/carte" "$CARTELLA/cache" "$CARTELLA/tak-vuota"
# solo la cima di ogni cartella: dentro "carte" ci possono essere decine di GB gia' a posto
for c in dati carte carte/icaro-tiles carte/dem_data carte/www cache cache/icaro-meteo cache/icaro-meteo/grib-tmp \
         cache/www-meteo cache/www-meteo/gfs cache/www-meteo/openmeteo cache/www-meteo/snow; do
  chown 1000:1000 "$CARTELLA/$c" 2>/dev/null || { [ -n "${TAKIT_PROVA_SENZA_CHOWN:-}" ] || { echo "ERRORE: non riesco a dare la cartella $c all'utente dei contenitori."; exit 1; }; }
done
libero=$(df -Pk "$CARTELLA/carte" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
echo "  ✔ cartelle pronte (dati, carte, cache meteo); spazio libero per le carte: ${libero:-?} GB"
if [ -z "$(ls -A "$CARTELLA/carte/icaro-tiles" 2>/dev/null)" ]; then
  echo "  ! La cartella delle carte e' vuota: l'Hub parte, ma senza carte proprie finche' non vengono portate o importate"
  echo "    (sul Raspberry del gestore pesano circa 76 GB). Stanno in $CARTELLA/carte."
fi

# ---------------------------------------------------------------------------------------------------
echo "== Login unico"
# Lo stesso collegamento che il modulo ICARO fa per un Hub che gira altrove, con l'indirizzo di questo server. I
# codici non si scaricano: finiscono in un file che legge solo l'amministratore del server e che Docker da' all'Hub.
hub="https://$NOME_PUBBLICO"
consegna=$(mktemp "$CARTELLA/.codici.XXXXXX")
if ! printf '%s\n%s\n' "$hub" "$RUOLO" | TAKIT_CONSEGNA="$consegna" python3 "$QUI/../../icaro/azioni/icaro.py" collega --impianto "$TAKIT_IMPIANTO" \
     > "$REGISTRI/login.log" 2>&1 || ! grep -q '^ICARO_OIDC_CLIENT_SECRET=.' "$consegna"; then
  rm -f "$consegna"
  echo "ERRORE: non riesco a collegare l'Hub al login unico. Che cosa ha detto:"
  grep -E "ERRORE|^!" "$REGISTRI/login.log" | head -n 6 | cut -c1-300 | nascondi
  exit 1
fi
# solo le righe ICARO_OIDC_*, senza le virgolette attorno all'elenco dei ruoli (Docker le passerebbe cosi' come sono)
grep -E '^ICARO_OIDC_[A-Z_]+=' "$consegna" | sed -E 's/^(ICARO_OIDC_GROUP_ROLES)="(.*)"$/\1=\2/' > "$consegna.env"
rm -f "$consegna"
if ! cmp -s "$consegna.env" "$LOGIN_ENV"; then
  chmod 600 "$consegna.env" && mv "$consegna.env" "$LOGIN_ENV"
  echo "  ✔ l'Hub entra nel login di questo server come $hub (chi non amministra e' \"$RUOLO\")"
else
  rm -f "$consegna.env"
  echo "  ✔ collegamento con il login gia' a posto"
fi
exit 0
