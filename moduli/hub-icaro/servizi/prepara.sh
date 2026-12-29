#!/usr/bin/env bash
# Prima dell'accensione: scarica dal registro del gestore di ICARO le immagini della versione da installare (con il
# token di sola lettura dato dall'amministratore), controlla che siano quelle giuste e che la versione sia verificata
# con questo stack, prepara le cartelle, scrive le impostazioni di questo server e collega l'Hub al login unico. Lo
# lancia il motore. Si puo' rilanciare: quello che e' gia' a posto non viene rifatto.
#
# La versione la sceglie il motore e arriva in HUB_ICARO_VERSIONE (voce "versione" della scheda): all'installazione
# quella provata dai manutentori, poi quella scelta con "Aggiorna alla ..." nella pagina del modulo, che compare quando
# una versione nuova ha superato il controllo di compatibilita' (la prova su una copia, prova/prova-versione.sh). Prima
# di cambiare, il database dell'Hub viene messo da parte; le immagini della versione di prima restano sul server, e se
# l'aggiornamento non riesce il motore rimette quella.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_IMPIANTO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"
[ -n "$PASS_DB" ] || { echo "ERRORE: manca il segreto del database dell'Hub. Premere di nuovo \"Installa\": il motore lo crea."; exit 1; }
V=${HUB_ICARO_VERSIONE:-}
if ! [[ $V =~ ^[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}$ ]]; then
  echo "ERRORE: il motore non ha indicato quale versione di ICARO installare (letto \"$V\"). Questo file lo lancia il motore."
  exit 1
fi
RUOLO=${TAKIT_RISPOSTA_RUOLO:-user}
# L'indirizzo che la pagina pubblica sulla privacy dell'Hub mostra come contatto. Senza, ICARO mostra quello del suo
# autore: per questo la domanda e' obbligatoria e qui si controlla che sia un indirizzo.
CONTATTO=$(printf '%s' "${TAKIT_RISPOSTA_CONTATTO:-}" | tr -d '[:space:]')
if ! [[ $CONTATTO =~ ^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})+$ ]]; then
  echo "ERRORE: l'email di contatto per la privacy non è un indirizzo valido (letto \"${CONTATTO:0:80}\")."
  echo "  Correggerla con \"Cambia i dati scritti all'installazione\" e riprovare."
  exit 1
fi
umask 077
mkdir -p "$CARTELLA" "$REGISTRI"
chmod 700 "$CARTELLA"

# ---------------------------------------------------------------------------------------------------
echo "== Immagini di ICARO $V"
# La versione e' verificata con questo stack? Il motore installa solo quelle provate dai manutentori o che qui hanno
# superato la prova su una copia; qui si ricontrolla prima di scaricare.
riga_provata=$(riga_della_versione "$V" "$PROVATE")
riga_compatibile=$(riga_della_versione "$V" "$COMPATIBILI")
if [ -z "$riga_provata" ] && [ -z "$riga_compatibile" ]; then
  echo "ERRORE: la versione $V di ICARO non è ancora stata verificata con questo stack: non viene installata."
  echo "  Nessuna modifica: l'Hub resta com'è."
  exit 1
fi
if [ -n "$(impronta_in_riga "$riga_provata" api)" ]; then
  echo "  ✔ versione $V provata dai manutentori dello stack"
elif [ -n "$riga_provata" ]; then
  echo "  ✔ versione $V nota allo stack (le impronte delle immagini restano annotate su questo server)"
else
  echo "  ✔ versione $V verificata su una copia su questo server"
fi
gia_qui=si
for nome in api worker edge; do
  "$D" image inspect "takit/hub-icaro-$nome:$V" >/dev/null 2>&1 || gia_qui=""
done
[ -n "$(riga_della_versione "$V" "$VISTE")" ] || gia_qui=""
if [ -n "$gia_qui" ]; then
  echo "  ✔ immagini già scaricate e verificate"
else
  if [ -z "$UTENTE_REGISTRO" ] || [ -z "$TOKEN_REGISTRO" ]; then
    echo "ERRORE: manca l'accesso alle immagini di ICARO. Premere \"Accesso alle immagini di ICARO\" in questa pagina,"
    echo "  poi di nuovo \"Installa\"."
    exit 1
  fi
  if ! scarica_immagini "$V"; then
    echo "ERRORE: $MOTIVO."
    echo "  Nessuna modifica: l'Hub resta com'è."
    exit 1
  fi
  echo "  ✔ immagini della versione $V scaricate e verificate"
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
      echo "  ✔ database della versione $in_uso salvato in $PRIMA (senza le carte importate)"
      ls -1t "$PRIMA"/icaro-*.sql.gz 2>/dev/null | tail -n +4 | while IFS= read -r vecchia; do rm -f "$vecchia"; done
    else
      rm -f "$copia"
      echo "ERRORE: salvataggio del database dell'Hub non riuscito: la versione non viene cambiata. Nessuna modifica."
      exit 1
    fi
  else
    echo "  - il database dell'Hub non è attivo: nessun dato da salvare"
  fi
fi
for nome in api worker edge; do
  "$D" tag "takit/hub-icaro-$nome:$V" "takit/hub-icaro-$nome:corrente" || { echo "ERRORE: impossibile mettere in uso l'immagine $nome."; exit 1; }
done
# Le immagini "corrente" e il file del login sono cambiati: all'accensione Docker Compose se ne accorge e rifa' da
# solo i contenitori che li usano.
printf '%s\n' "$V" > "$IN_USO"
# Restano le immagini di questa versione e di quella di prima (per tornare indietro). Le altre si rimuovono, tranne
# quelle di una versione piu' nuova gia' verificata su una copia (pronta per il prossimo aggiornamento).
"$D" image ls --format '{{.Tag}}' "takit/hub-icaro-api" 2>/dev/null | sort -u | while IFS= read -r t; do
  [[ $t =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] && [ "$t" != "$V" ] && [ "$t" != "$in_uso" ] || continue
  [ -z "$(riga_della_versione "$t" "$COMPATIBILI")" ] || [ "$(printf '%s\n%s\n' "$t" "$V" | sort -V | tail -n 1)" != "$t" ] || continue
  togli_immagini "$t"
done

# ---------------------------------------------------------------------------------------------------
echo "== Cartelle"
# I contenitori di ICARO girano come utente 1000: le loro cartelle sono sue. Quella del database la prepara PostGIS.
mkdir -p "$CARTELLA/database" "$CARTELLA/dati" "$CARTELLA/tak" "$CARTELLA/backup-icaro" \
         "$CARTELLA/carte/icaro-tiles" "$CARTELLA/carte/dem_data" "$CARTELLA/carte/www" "$CARTELLA/carte/osm-pbf" "$CARTELLA/carte/maps" \
         "$CARTELLA/cache/icaro-meteo/grib-tmp" "$CARTELLA/cache/www-meteo/gfs" "$CARTELLA/cache/www-meteo/openmeteo" "$CARTELLA/cache/www-meteo/snow"
# "tak": il certificato con cui l'Hub si collega al TAK Server, se e' stato creato ("Certificato TAK dell'Hub"). Fino al
# 13/12/2026 era "tak-vuota", sempre vuota: se c'e' ancora (e' vuota) si toglie
chmod 700 "$CARTELLA/dati" "$CARTELLA/backup-icaro" "$CARTELLA/tak"
# Carte e meteo leggibili da tutti, come le crea il pacchetto di ICARO (senza umask): le pagine (nginx) girano con un
# utente diverso da 1000 e servono da qui carte, livelli meteo e file statici. Fino alla 2.6.0 queste cartelle
# nascevano con l'umask 077 di questo file, solo per 1000: alle pagine "Permission denied" (diagnosi di takit lab del
# 14/12/2026) e in ICARO Web niente livelli meteo. Dentro restano segreti solo dati, tak e backup-icaro (700).
CARTELLE_LEGGIBILI=(carte carte/icaro-tiles carte/dem_data carte/www carte/osm-pbf carte/maps cache cache/icaro-meteo
                    cache/icaro-meteo/grib-tmp cache/www-meteo cache/www-meteo/gfs cache/www-meteo/openmeteo cache/www-meteo/snow)
for c in "${CARTELLE_LEGGIBILI[@]}"; do chmod 755 "$CARTELLA/$c"; done
rmdir "$CARTELLA/tak-vuota" 2>/dev/null || true
# solo la cima di ogni cartella: dentro "carte" ci possono essere decine di GB gia' a posto
# (13/12/2026) carte/maps: dalla 0.3.2 le carte MBTiles di OpenFreeMap
for c in dati tak backup-icaro carte carte/icaro-tiles carte/dem_data carte/www carte/osm-pbf carte/maps cache cache/icaro-meteo \
         cache/icaro-meteo/grib-tmp cache/www-meteo cache/www-meteo/gfs cache/www-meteo/openmeteo cache/www-meteo/snow; do
  chown 1000:1000 "$CARTELLA/$c" 2>/dev/null || { [ -n "${TAKIT_PROVA_SENZA_CHOWN:-}" ] || { echo "ERRORE: impossibile assegnare la cartella $c all'utente dei contenitori."; exit 1; }; }
done
libero=$(df -Pk "$CARTELLA/carte" 2>/dev/null | awk 'NR==2 {print int($4/1048576)}')
echo "  ✔ cartelle pronte (dati, carte, cache meteo, backup di ICARO); spazio libero per le carte: ${libero:-?} GB"
if [ -z "$(ls -A "$CARTELLA/carte/icaro-tiles" 2>/dev/null)" ]; then
  echo "  ! La cartella delle carte è vuota: l'Hub funziona, ma senza carte proprie finché non vengono copiate o importate"
  echo "    (sul Raspberry del gestore occupano circa 100 GB). La cartella è $CARTELLA/carte."
fi

# ---------------------------------------------------------------------------------------------------
echo "== Impostazioni di questo server"
# L'indirizzo di contatto della pagina sulla privacy, e il nome pubblico dell'Hub che la sua gestione controlla
# ("Tunnel pubblico"): senza, ICARO chiederebbe lo stato all'Hub del suo gestore. Le legge Docker (env_file).
impostazioni=$(mktemp "$CARTELLA/.hub.XXXXXX")
printf 'ICARO_CONTACT_EMAIL=%s\nICARO_PUBLIC_HUB=%s\n' "$CONTATTO" "$NOME_PUBBLICO" > "$impostazioni"
# Il pannello DRONI (29/12/2026): i video del modulo Video si aprono sotto l'indirizzo dell'Hub stesso, dove vale il suo
# login (voce "percorsi" della scheda). {path} lo sostituisce ICARO. ICARO_VIDEO_HOST e' invece il nome del server scritto
# nei messaggi TAK dei droni. Ci sono sempre: senza il modulo Video quegli indirizzi non rispondono, e installarlo dopo
# non richiede di ripetere l'installazione dell'Hub.
printf 'ICARO_VIDEO_HOST=takserver.%s\nICARO_VIDEO_HLS=https://%s/video/hls/{path}/index.m3u8\nICARO_VIDEO_WHEP=https://%s/video/webrtc/{path}/whep\n' \
  "$TAKIT_DOMINIO" "$NOME_PUBBLICO" "$NOME_PUBBLICO" >> "$impostazioni"
if ! cmp -s "$impostazioni" "$CARTELLA/hub.env"; then
  chmod 600 "$impostazioni" && mv "$impostazioni" "$CARTELLA/hub.env"
else
  rm -f "$impostazioni"
fi
echo "  ✔ contatto della privacy: $CONTATTO; indirizzo pubblico: $NOME_PUBBLICO"

# ---------------------------------------------------------------------------------------------------
echo "== Login unico"
# Il collegamento al login con l'indirizzo di questo server. I codici non si scaricano: finiscono in un file che legge
# solo l'amministratore del server e che Docker da' all'Hub.
hub="https://$NOME_PUBBLICO"
consegna=$(mktemp "$CARTELLA/.codici.XXXXXX")
if ! printf '%s\n%s\n' "$hub" "$RUOLO" | TAKIT_CONSEGNA="$consegna" python3 "$QUI/icaro.py" collega --impianto "$TAKIT_IMPIANTO" \
     > "$REGISTRI/login.log" 2>&1 || ! grep -q '^ICARO_OIDC_CLIENT_SECRET=.' "$consegna"; then
  rm -f "$consegna"
  echo "ERRORE: collegamento dell'Hub al login unico non riuscito. Dettagli:"
  grep -E "ERRORE|^!" "$REGISTRI/login.log" | head -n 6 | nascondi | cut -c1-300
  exit 1
fi
# solo le righe ICARO_OIDC_*, senza le virgolette attorno all'elenco dei ruoli (Docker le passerebbe cosi' come sono)
grep -E '^ICARO_OIDC_[A-Z_]+=' "$consegna" | sed -E 's/^(ICARO_OIDC_GROUP_ROLES)="(.*)"$/\1=\2/' > "$consegna.env"
rm -f "$consegna"
if ! cmp -s "$consegna.env" "$LOGIN_ENV"; then
  chmod 600 "$consegna.env" && mv "$consegna.env" "$LOGIN_ENV"
  echo "  ✔ l'Hub usa il login di questo server come $hub (chi non amministra ha il ruolo \"$RUOLO\")"
else
  rm -f "$consegna.env"
  echo "  ✔ collegamento con il login già configurato"
fi
exit 0
