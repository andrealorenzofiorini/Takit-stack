#!/usr/bin/env bash
# Prima dell'accensione: scarica il codice ufficiale di TAK Portal alla versione da installare, costruisce
# l'immagine, mette al loro posto il certificato per il TAK Server e la chiave per il login, scrive le
# impostazioni. Lo lancia il motore, sia per installare sia per passare a una versione nuova autorizzata
# dalla console. Si puo' rilanciare: quello che e' gia' a posto non viene rifatto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/comune.sh"
[ -n "$PASS_DB" ] && [ -n "$CHIAVE_LOGIN" ] && [ -n "$PASS_P12" ] || {
  echo "ERRORE: tra i segreti mancano quelli del portale. Premi di nuovo \"Installa\": li crea il motore."; exit 1; }
V=$(versione_da_installare) || exit 1
umask 077
mkdir -p "$CARTELLA" "$SORGENTE" "$REGISTRI" "$DATI_PORTALE/certs"
chmod 700 "$DATI_PORTALE"

# ---------------------------------------------------------------------------------------------------
echo "== Codice di TAK Portal"
if [ -s "$SORGENTE/$V/package.json" ] && [ -s "$SORGENTE/$V/Dockerfile" ] && [ -s "$SORGENTE/$V.commit" ]; then
  echo "  ✔ versione $V: gia' scaricata"
else
  command -v git >/dev/null 2>&1 || { echo "ERRORE: su questo server manca git."; exit 1; }
  echo "  scarico la versione $V dal progetto ufficiale..."
  rm -rf "$SORGENTE/$V.nuovo"
  # Il codice si scarica con i permessi normali dei file: finiscono cosi' come sono dentro l'immagine, e
  # stringerli qui li renderebbe illeggibili a un programma che un domani non girasse piu' da amministratore.
  # La cartella sta comunque dentro quella dei dati del modulo, che legge solo l'amministratore del server.
  if ! (umask 022; git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$V" "$PROGETTO" "$SORGENTE/$V.nuovo") \
       > "$REGISTRI/scarico-$V.log" 2>&1; then
    echo "ERRORE: non riesco a scaricare la versione $V di TAK Portal. Ultime righe:"
    tail -n 6 "$REGISTRI/scarico-$V.log" | cut -c1-220
    rm -rf "$SORGENTE/$V.nuovo"
    exit 1
  fi
  codice=$(git -C "$SORGENTE/$V.nuovo" rev-parse HEAD 2>/dev/null) || codice=""
  # Il nome di una versione si puo' spostare; il codice no. Si confronta con quello provato con lo stack o,
  # per una versione nuova, con quello annotato la prima volta che e' stata scaricata.
  atteso=$(sed -n "s/^$V //p" "$QUI/versioni-provate.txt" | head -n 1)
  [ -n "$atteso" ] || atteso=$(cat "$SORGENTE/$V.commit" 2>/dev/null || true)
  if [ -z "$codice" ] || { [ -n "$atteso" ] && [ "$atteso" != "$codice" ]; }; then
    echo "ERRORE: il codice scaricato per la versione $V non e' quello atteso."
    echo "  atteso:    ${atteso:-?}"
    echo "  scaricato: ${codice:-?}"
    echo "  Non lo installo: qualcuno ha cambiato che cosa c'e' sotto quel numero di versione. Va guardato a mano."
    rm -rf "$SORGENTE/$V.nuovo"
    exit 1
  fi
  scritta=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("version", ""))' \
              "$SORGENTE/$V.nuovo/package.json" 2>/dev/null) || scritta=""
  if [ "$scritta" != "$V" ] || [ ! -s "$SORGENTE/$V.nuovo/Dockerfile" ] || [ ! -s "$SORGENTE/$V.nuovo/docker-compose.yml" ]; then
    echo "ERRORE: quello che ho scaricato non sembra la versione $V di TAK Portal (dentro c'e' scritto \"${scritta:-niente}\")."
    rm -rf "$SORGENTE/$V.nuovo"
    exit 1
  fi
  rm -rf "$SORGENTE/$V.nuovo/.git" "$SORGENTE/$V"
  mv "$SORGENTE/$V.nuovo" "$SORGENTE/$V"
  printf '%s\n' "$codice" > "$SORGENTE/$V.commit"
  # (4/12/2026) Niente piu' "non e' tra quelle provate da chi cura lo stack": una versione si installa perche' ha
  # passato il controllo di compatibilita' su questo server (prova/prova-versione.sh), e basta quello. L'elenco
  # versioni-provate.txt non si allunga piu' a mano: resta per le versioni vecchie che ci sono scritte.
  echo "  ✔ versione $V scaricata (codice ${codice:0:12})"
fi
# Il file dei servizi di questo modulo ricalca quello ufficiale. Se questa versione ne porta uno diverso,
# TAK Portal si accende in un altro modo e accenderlo alla vecchia maniera puo' lasciarlo a meta'.
impronta=$(sha256sum "$SORGENTE/$V/docker-compose.yml" | cut -d' ' -f1)
if ! grep -qx "$impronta" "$QUI/servizi-conosciuti.txt"; then
  echo "ERRORE: la versione $V di TAK Portal si accende in un modo diverso da quello che questo stack conosce"
  echo "  (il suo file dei servizi e' cambiato). Non la installo: prima va aggiornato lo stack."
  echo "  Il portale resta com'e'. Manda questa riga a chi cura lo stack: docker-compose.yml $impronta"
  exit 1
fi

# ---------------------------------------------------------------------------------------------------
echo "== Immagine"
if "$D" image inspect "takit/tak-portal:$V" >/dev/null 2>&1; then
  echo "  ✔ versione $V: gia' costruita"
else
  if ! "$D" buildx version >/dev/null 2>&1; then
    echo "ERRORE: su questo server manca il costruttore di immagini che TAK Portal richiede."
    echo "  Si mette una volta sola, dal terminale del server, con:  apt-get install -y docker-buildx"
    exit 1
  fi
  echo "  costruisco l'immagine della versione $V (puo' volerci una decina di minuti)..."
  # Quello che Docker scrive finisce in un file; sullo schermo arriva solo se va male, e solo la fine.
  if ! DOCKER_BUILDKIT=1 "$D" build --progress=plain -t "takit/tak-portal:$V" \
         --label "org.takit.codice=$(cat "$SORGENTE/$V.commit")" "$SORGENTE/$V" > "$REGISTRI/immagine-$V.log" 2>&1; then
    echo "ERRORE: la costruzione non e' riuscita. Ultime righe (il resto e' in $REGISTRI/immagine-$V.log):"
    tail -n 40 "$REGISTRI/immagine-$V.log" | cut -c1-240 | nascondi
    exit 1
  fi
  echo "  ✔ versione $V: costruita"
fi

# ---------------------------------------------------------------------------------------------------
# Si sta passando a un'altra versione con il portale gia' in uso: prima si mette da parte il suo database.
# Una versione nuova puo' cambiarne la forma, e senza la copia non si potrebbe tornare a quella di prima.
in_uso=$("$D" inspect -f '{{.Config.Image}}' "$WEB" 2>/dev/null | sed 's/^.*://') || in_uso=""
if [ -n "$in_uso" ] && [ "$in_uso" != "$V" ]; then
  echo "== Copia prima di cambiare versione (dalla $in_uso alla $V)"
  if acceso "$DB"; then
    PRIMA="$CARTELLA/prima-di-aggiornare"
    mkdir -p "$PRIMA"
    chmod 700 "$PRIMA"
    copia="$PRIMA/takportal-$in_uso-$(date +%Y%m%d-%H%M%S)"
    if "$D" exec "$DB" pg_dump -U takportal takportal > "$copia.sql" 2>/dev/null && [ -s "$copia.sql" ]; then
      gzip -f "$copia.sql"
      cp "$DATI_PORTALE/settings.json" "$copia.settings.json" 2>/dev/null || true
      echo "  ✔ database e impostazioni della versione $in_uso messi da parte in $PRIMA"
      # ne restano le ultime cinque
      ls -1t "$PRIMA"/takportal-*.sql.gz 2>/dev/null | tail -n +6 | while IFS= read -r vecchia; do
        rm -f "$vecchia" "${vecchia%.sql.gz}.settings.json"
      done
    else
      rm -f "$copia.sql"
      echo "ERRORE: non riesco a mettere da parte il database del portale: non cambio versione."
      exit 1
    fi
  else
    echo "  - il database del portale non e' acceso: non c'e' niente da mettere da parte"
  fi
fi

# ---------------------------------------------------------------------------------------------------
echo "== Collegamento con il TAK Server"
for f in takit-servizi.p12 ca.pem; do
  if [ ! -s "$PER_I_SERVIZI/$f" ]; then
    echo "ERRORE: il TAK Server non ha ancora preparato il certificato per il portale."
    echo "  Nella pagina del TAK Server premi \"Aggiorna l'installazione\", poi torna qui."
    exit 1
  fi
done
if ! P="$PASS_P12" openssl pkcs12 -in "$PER_I_SERVIZI/takit-servizi.p12" -passin env:P -noout >/dev/null 2>&1; then
  echo "ERRORE: il certificato preparato dal TAK Server per il portale non si apre con la sua password."
  echo "  Nella pagina del TAK Server premi \"Aggiorna l'installazione\", poi torna qui."
  exit 1
fi
cambiato=""
metti() {   # da, a
  if ! cmp -s "$1" "$2"; then
    cp "$1" "$2.takit" && chmod 600 "$2.takit" && mv "$2.takit" "$2" || { echo "ERRORE: non riesco a scrivere $2."; exit 1; }
    cambiato=si
  fi
}
metti "$PER_I_SERVIZI/takit-servizi.p12" "$DATI_PORTALE/certs/webadmin.p12"
metti "$PER_I_SERVIZI/ca.pem" "$DATI_PORTALE/certs/tak-ca.pem"
echo "  ✔ certificato del portale e autorita' del TAK Server al loro posto"

# ---------------------------------------------------------------------------------------------------
echo "== Collegamento con il login"
pronto=""
for _ in $(seq 1 "${TAKIT_ATTESA_CHIAVE:-12}"); do
  if prova_la_chiave_del_login; then pronto=si; break; fi
  case "$ESITO_LOGIN" in NON-RISPONDE) break ;; esac
  sleep "${TAKIT_PAUSA_CHIAVE:-10}"     # Authentik applica il file con la chiave entro un minuto o due
done
if [ -z "$pronto" ]; then
  case "$ESITO_LOGIN" in
    NON-RISPONDE) echo "ERRORE: il login non risponde: il portale non potrebbe gestire utenti e gruppi. Controlla la pagina del login." ;;
    NON-AMMINISTRATORE*) echo "ERRORE: il login accetta la chiave del portale, ma non e' una chiave di amministratore." ;;
    *) echo "ERRORE: il login non accetta la chiave del portale (risposta ${ESITO_LOGIN#RIFIUTATO })." ;;
  esac
  case "$ESITO_LOGIN" in NON-RISPONDE) ;; *)
    echo "  Nella pagina del login premi \"Aggiorna l'installazione\", aspetta due minuti, poi torna qui." ;;
  esac
  exit 1
fi
echo "  ✔ il login accetta la chiave con cui il portale gestisce utenti e gruppi"
if ! modo_dell_elenco; then
  echo "ERRORE: l'elenco di utenti e gruppi del login lavora ancora nel modo lento (chiede al login a ogni domanda)."
  echo "  Con il portale acceso il login andrebbe in sovraccarico e il TAK Server smetterebbe di rispondere: non lo accendo."
  echo "  Nella pagina del login premi \"Aggiorna l'installazione\", poi \"Controlla l'elenco di utenti e gruppi\", poi torna qui."
  exit 1
fi
# qui si guarda solo l'impostazione; che dalla memoria risponda davvero lo misura il login ("Controlla l'elenco")
[ "$MODO_ELENCO" != "MEMORIA" ] || echo "  ✔ l'elenco di utenti e gruppi è impostato per rispondere dalla sua memoria"

# ---------------------------------------------------------------------------------------------------
echo "== Impostazioni"
# (5/12/2026) con la posta dello stack, se e' impostata: il motore ne da' le voci non segrete (TAKIT_POSTA_*), nome
# utente e chiave del fornitore stanno tra i segreti
esito=$(DOMINIO="$TAKIT_DOMINIO" CHIAVE_LOGIN="$CHIAVE_LOGIN" PASS_P12="$PASS_P12" PAGINA="${TAKIT_PAGINA:-}" \
        POSTA_SERVER="${TAKIT_POSTA_SERVER:-}" POSTA_PORTA="${TAKIT_POSTA_PORTA:-}" \
        POSTA_SICUREZZA="${TAKIT_POSTA_SICUREZZA:-}" POSTA_MITTENTE="${TAKIT_POSTA_MITTENTE:-}" \
        POSTA_UTENTE="$(segreto POSTA_UTENTE)" POSTA_PASSWORD="$PASS_POSTA" SEGNO_POSTA="$SEGNO_POSTA" \
        python3 -I "$QUI/impostazioni.py" "$DATI_PORTALE/settings.json") || { printf '%s\n' "$esito" | nascondi; exit 1; }
if printf '%s\n' "$esito" | grep -qx cambiate; then
  cambiato=si
  echo "  ✔ collegamenti scritti nelle impostazioni del portale"
else
  echo "  ✔ impostazioni gia' a posto"
fi
echo "  Amministra il portale chi sta nel gruppo scritto nelle sue impostazioni (all'inizio: authentik Admins)."
racconta_la_posta_del_portale "$(printf '%s\n' "$esito" | sed -n 's/^POSTA //p' | tail -n 1)"
# impostazioni o certificati cambiati con il portale acceso: dopo l'accensione va fatto ripartire
if [ -n "$cambiato" ] && acceso "$WEB"; then : > "$DA_RIAVVIARE"; fi
exit 0
