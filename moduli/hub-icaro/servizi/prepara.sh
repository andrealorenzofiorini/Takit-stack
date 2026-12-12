#!/usr/bin/env bash
# Prima dell'accensione: scarica dal registro del gestore di ICARO le immagini della versione da installare (con il
# token di sola lettura dato dall'amministratore), controlla che siano quelle giuste e che questo stack le conosca,
# prepara le cartelle, scrive le impostazioni di questo server e collega l'Hub al login unico. Lo lancia il motore.
# Si puo' rilanciare: quello che e' gia' a posto non viene rifatto.
#
# La versione la sceglie il motore e arriva in HUB_ICARO_VERSIONE (voce "versione" della scheda): all'installazione
# quella che lo stack conosce, poi quella scelta con "Aggiorna alla ..." nella pagina del modulo, che compare quando il
# controllo degli aggiornamenti ne trova una nuova che lo stack conosce. Prima di cambiare, il database dell'Hub viene
# messo da parte; le immagini della versione di prima restano sul server, e se l'aggiornamento non riesce il motore
# rimette quella.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_IMPIANTO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"
PROVATE=${TAKIT_HUB_ICARO_PROVATE:-$QUI/versioni-provate.txt}
[ -n "$PASS_DB" ] || { echo "ERRORE: tra i segreti manca quello del database dell'Hub. Premi di nuovo \"Installa\": lo crea il motore."; exit 1; }
V=${HUB_ICARO_VERSIONE:-}
if ! [[ $V =~ ^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$ ]]; then
  echo "ERRORE: il motore non ha detto quale versione di ICARO installare (ho letto \"$V\"). Questo file lo lancia il motore."
  exit 1
fi
RUOLO=${TAKIT_RISPOSTA_RUOLO:-user}
# L'indirizzo che la pagina pubblica sulla privacy dell'Hub mostra come contatto. Senza, ICARO mostra quello del suo
# autore: per questo la domanda e' obbligatoria e qui si controlla che sia un indirizzo.
CONTATTO=$(printf '%s' "${TAKIT_RISPOSTA_CONTATTO:-}" | tr -d '[:space:]')
if ! [[ $CONTATTO =~ ^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})+$ ]]; then
  echo "ERRORE: l'email di contatto per la privacy non sembra un indirizzo (ho letto \"${CONTATTO:0:80}\")."
  echo "  Correggila con \"Cambia i dati scritti all'installazione\" e riprova."
  exit 1
fi
umask 077
mkdir -p "$CARTELLA" "$REGISTRI"
chmod 700 "$CARTELLA"

# ---------------------------------------------------------------------------------------------------
echo "== Immagini di ICARO $V"
# Questo stack la conosce? Solo le versioni scritte in versioni-provate.txt: il motore ne sceglie una di quelle, e qui
# si ricontrolla prima di scaricare. Le immagini di ICARO non dicono ancora se si accendono come lo stack sa fare
# (l'etichetta org.icaro.patto-stack chiesta al gestore non c'e'): una versione nuova la aggiunge chi cura lo stack,
# dopo averla letta.
riga_provata=$(riga_della_versione "$V" "$PROVATE")
if [ -z "$riga_provata" ]; then
  echo "ERRORE: la versione $V di ICARO questo stack non la conosce ancora. Non la installo: l'Hub resta com'e'."
  exit 1
fi
gia_qui=si
for nome in api worker edge; do
  "$D" image inspect "takit/hub-icaro-$nome:$V" >/dev/null 2>&1 || gia_qui=""
done
[ -n "$(riga_della_versione "$V" "$VISTE")" ] || gia_qui=""
if [ -n "$gia_qui" ]; then
  echo "  ✔ gia' scaricate e controllate"
else
  if [ -z "$UTENTE_REGISTRO" ] || [ -z "$TOKEN_REGISTRO" ]; then
    echo "ERRORE: manca l'accesso alle immagini di ICARO. Premi \"Accesso alle immagini di ICARO\" in questa pagina,"
    echo "  poi di nuovo \"Installa\"."
    exit 1
  fi
  # Le credenziali del registro servono solo per scaricare: stanno in una cartella temporanea, non nella
  # configurazione di Docker del server, e se ne vanno appena finito.
  CONF=$(mktemp -d "$CARTELLA/.accesso.XXXXXX") || { echo "ERRORE: non riesco a creare una cartella temporanea."; exit 1; }
  trap 'rm -rf "$CONF"' EXIT
  if ! printf '%s' "$TOKEN_REGISTRO" | "$D" --config "$CONF" login "${REGISTRO%%/*}" -u "$UTENTE_REGISTRO" --password-stdin \
       > "$REGISTRI/accesso.log" 2>&1; then
    echo "ERRORE: il registro delle immagini non accetta l'accesso di $UTENTE_REGISTRO: il token e' scaduto o e' stato"
    echo "  revocato? Rifai \"Accesso alle immagini di ICARO\" con un token nuovo. Che cosa ha detto:"
    tail -n 3 "$REGISTRI/accesso.log" | cut -c1-200 | nascondi | sed 's/^/    /'
    exit 1
  fi
  for nome in api worker edge; do
    echo "  scarico $nome (la prima volta puo' volerci qualche minuto)..."
    if ! "$D" --config "$CONF" pull "$REGISTRO/icaro-hub-$nome:$V" > "$REGISTRI/scarico-$nome-$V.log" 2>&1; then
      if grep -qiE "manifest unknown|not found" "$REGISTRI/scarico-$nome-$V.log"; then
        echo "ERRORE: nel registro di ICARO non c'e' la versione $V: forse il gestore l'ha tolta. \"Versioni di ICARO"
        echo "  pubblicate\" dice quali ci sono. L'Hub resta com'e'."
      elif grep -qiE "denied|unauthori[sz]ed|forbidden" "$REGISTRI/scarico-$nome-$V.log"; then
        echo "ERRORE: il registro non lascia scaricare la versione $V a $UTENTE_REGISTRO: o il gestore di ICARO non gli ha"
        echo "  dato la lettura delle immagini, o la versione $V non c'e'. \"Versioni di ICARO pubblicate\" dice quali si leggono."
      else
        echo "ERRORE: non riesco a scaricare l'immagine $nome della versione $V. Ultime righe:"
        tail -n 6 "$REGISTRI/scarico-$nome-$V.log" | cut -c1-220 | nascondi | sed 's/^/    /'
      fi
      exit 1
    fi
  done
  rm -rf "$CONF"
  trap - EXIT

  # Le immagini sono quelle della versione? E sono le stesse di quando questa versione e' stata provata con lo stack,
  # o scaricata qui la prima volta? Un'etichetta del registro si puo' spostare; l'impronta di un'immagine no.
  riga_vista=$(riga_della_versione "$V" "$VISTE")
  nuova_riga=$V
  for nome in api worker edge; do
    immagine="$REGISTRO/icaro-hub-$nome:$V"
    scritta=$("$D" image inspect --format '{{index .Config.Labels "org.opencontainers.image.version"}}' "$immagine" 2>/dev/null) || scritta=""
    [ "$scritta" != "<no value>" ] || scritta=""        # cosi' Docker dice "etichetta che non c'e'"
    if [ "$scritta" != "$V" ]; then
      echo "ERRORE: l'immagine $nome dice di essere la versione \"${scritta:-nessuna}\", non la $V. Non la installo:"
      echo "  va detto al gestore di ICARO."
      exit 1
    fi
    impronta=$("$D" image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$immagine" 2>/dev/null \
               | sed -n "s#^$REGISTRO/icaro-hub-$nome@##p" | head -n 1)
    if ! [[ $impronta =~ ^sha256:[0-9a-f]{64}$ ]]; then
      echo "ERRORE: non riesco a leggere l'impronta dell'immagine $nome: non la installo."
      exit 1
    fi
    attesa=$(impronta_in_riga "$riga_provata" "$nome")
    quando="provata con questo stack"
    if [ -z "$attesa" ]; then attesa=$(impronta_in_riga "$riga_vista" "$nome"); quando="scaricata qui la prima volta"; fi
    if [ -n "$attesa" ] && [ "$attesa" != "$impronta" ]; then
      echo "ERRORE: l'immagine $nome della versione $V non e' quella $quando."
      echo "  allora:  $attesa"
      echo "  adesso:  $impronta"
      echo "  Non la installo: dietro allo stesso numero di versione ci sono immagini diverse. Va chiesto al gestore di ICARO."
      exit 1
    fi
    nuova_riga+=" $nome=$impronta"
  done
  if [ -n "$(impronta_in_riga "$riga_provata" api)" ]; then
    echo "  ✔ la versione $V e' stata provata con questo stack"
  else
    echo "  ✔ la versione $V e' una di quelle che questo stack conosce (le impronte di queste immagini restano annotate qui)"
  fi
  for nome in api worker edge; do
    "$D" tag "$REGISTRO/icaro-hub-$nome:$V" "takit/hub-icaro-$nome:$V" || { echo "ERRORE: non riesco a dare il nome dello stack all'immagine $nome."; exit 1; }
  done
  [ -n "$riga_vista" ] || printf '%s\n' "$nuova_riga" >> "$VISTE"
  echo "  ✔ immagini della versione $V scaricate e controllate"
fi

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
# Restano le immagini di questa versione e di quella di prima (per tornare indietro); le altre si tolgono.
for nome in api worker edge; do
  "$D" image ls --format '{{.Tag}}' "takit/hub-icaro-$nome" 2>/dev/null | while IFS= read -r t; do
    [[ $t =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] && [ "$t" != "$V" ] && [ "$t" != "$in_uso" ] || continue
    "$D" rmi "takit/hub-icaro-$nome:$t" "$REGISTRO/icaro-hub-$nome:$t" >/dev/null 2>&1 || true
  done
done

# ---------------------------------------------------------------------------------------------------
echo "== Cartelle"
# I contenitori di ICARO girano come utente 1000: le loro cartelle sono sue. Quella del database la prepara PostGIS.
mkdir -p "$CARTELLA/database" "$CARTELLA/dati" "$CARTELLA/tak-vuota" "$CARTELLA/backup-icaro" \
         "$CARTELLA/carte/icaro-tiles" "$CARTELLA/carte/dem_data" "$CARTELLA/carte/www" "$CARTELLA/carte/osm-pbf" \
         "$CARTELLA/cache/icaro-meteo/grib-tmp" "$CARTELLA/cache/www-meteo/gfs" "$CARTELLA/cache/www-meteo/openmeteo" "$CARTELLA/cache/www-meteo/snow"
chmod 700 "$CARTELLA/dati" "$CARTELLA/backup-icaro"
chmod 755 "$CARTELLA/carte" "$CARTELLA/cache" "$CARTELLA/tak-vuota"
# solo la cima di ogni cartella: dentro "carte" ci possono essere decine di GB gia' a posto
for c in dati backup-icaro carte carte/icaro-tiles carte/dem_data carte/www carte/osm-pbf cache cache/icaro-meteo \
         cache/icaro-meteo/grib-tmp cache/www-meteo cache/www-meteo/gfs cache/www-meteo/openmeteo cache/www-meteo/snow; do
  chown 1000:1000 "$CARTELLA/$c" 2>/dev/null || { [ -n "${TAKIT_PROVA_SENZA_CHOWN:-}" ] || { echo "ERRORE: non riesco a dare la cartella $c all'utente dei contenitori."; exit 1; }; }
done
libero=$(df -Pk "$CARTELLA/carte" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
echo "  ✔ cartelle pronte (dati, carte, cache meteo, backup di ICARO); spazio libero per le carte: ${libero:-?} GB"
if [ -z "$(ls -A "$CARTELLA/carte/icaro-tiles" 2>/dev/null)" ]; then
  echo "  ! La cartella delle carte e' vuota: l'Hub parte, ma senza carte proprie finche' non vengono portate o importate"
  echo "    (sul Raspberry del gestore pesano circa 100 GB). Stanno in $CARTELLA/carte."
fi

# ---------------------------------------------------------------------------------------------------
echo "== Impostazioni di questo server"
# L'indirizzo di contatto della pagina sulla privacy, e il nome pubblico dell'Hub che la sua gestione controlla
# ("Tunnel pubblico"): senza, ICARO chiederebbe lo stato all'Hub del suo gestore. Le legge Docker (env_file).
impostazioni=$(mktemp "$CARTELLA/.hub.XXXXXX")
printf 'ICARO_CONTACT_EMAIL=%s\nICARO_PUBLIC_HUB=%s\n' "$CONTATTO" "$NOME_PUBBLICO" > "$impostazioni"
if ! cmp -s "$impostazioni" "$CARTELLA/hub.env"; then
  chmod 600 "$impostazioni" && mv "$impostazioni" "$CARTELLA/hub.env"
else
  rm -f "$impostazioni"
fi
echo "  ✔ contatto della privacy: $CONTATTO; indirizzo pubblico: $NOME_PUBBLICO"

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
