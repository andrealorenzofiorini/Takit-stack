# Pezzo comune ai file del TAK Server (prepara.sh e l'azione che rifa' i certificati). Da solo non fa nulla:
# lo legge chi lo include con "source", dopo aver controllato che TAKIT_DATI e TAKIT_SEGRETI ci siano.
#
# Autorita' e certificati seguono la guida ufficiale (TAK Server Configuration Guide), usando gli script del
# pacchetto cosi' come sono:
#   Appendice B  cert-metadata.sh con paese, regione, citta', organizzazione, unita';
#                ./makeRootCa.sh                     l'autorita' radice
#                ./makeCert.sh server <nome>         il certificato del server (la guida usa "takserver";
#                                                    qui il nome pubblico, takserver.<dominio>)
#                ./makeCert.sh client admin          il certificato dell'amministratore
#   Appendice C  l'autorita' intermedia che firma i certificati chiesti dai dispositivi:
#                ./makeCert.sh ca <nome>             che produce anche il deposito "<nome>-signing.jks"
#                e la voce certificateSigning in CoreConfig.xml
#   Appendice E  "Quick Connect": sulla porta dell'arruolamento (8446), e solo li', un certificato pubblico
#                (Let's Encrypt), nel deposito letsencrypt-server-cert.jks scritto sul connettore 8446.
#                Mai nella voce <tls> e mai tra le autorita' di cui fidarsi.
# Alla domanda di makeCert.sh "le prossime firme le fa questa autorita'?" si risponde si': server,
# amministratore e dispositivi sono firmati dall'intermedia, come sul server takit di oggi.

D=${TAKIT_DOCKER:-docker}
APERTO="$TAKIT_DATI/nucleo-tak/pacchetto-aperto"
FILES="$APERTO/tak/certs/files"
SERVER=takit-nucleo-tak-server-1
# Il diario di un aggiornamento del pacchetto in corso (azioni/pacchetto.py): finche' c'e', il pacchetto non si tocca
DIARIO_AGGIORNAMENTO="$TAKIT_DATI/nucleo-tak/aggiornamento.json"
# Il nome con cui i dispositivi raggiungono il server. Il certificato del server porta questo nome (cosi' chi
# controlla il nome lo trova), e per questo nome l'ingresso ottiene il certificato pubblico dell'arruolamento.
NOME_SERVER="takserver.${TAKIT_DOMINIO:-}"
LE_NOME=letsencrypt-server-cert      # il nome che usa la guida per il deposito del certificato pubblico
segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
PASS_DB=$(segreto TAK_DB_PASSWORD)
PASS_CERT=$(segreto TAK_CERT_PASSWORD)
PASS_ELENCO=$(segreto LDAP_SERVIZIO_PASSWORD)      # c'e' solo dove c'e' un login; vedi piu' sotto
[ -n "$PASS_DB" ] && [ -n "$PASS_CERT" ] || { echo "ERRORE: tra i segreti mancano quelli del TAK Server."; exit 1; }
REGISTRI="$TAKIT_DATI/nucleo-tak/costruzione"
mkdir -p "$REGISTRI"
nascondi() {
  if [ -n "$PASS_ELENCO" ]; then sed -e "s/$PASS_CERT/•••/g" -e "s/$PASS_DB/•••/g" -e "s/$PASS_ELENCO/•••/g"
  else sed -e "s/$PASS_CERT/•••/g" -e "s/$PASS_DB/•••/g"; fi
}

# ---- Utenti e gruppi: l'elenco (LDAP) del login, se su questo server c'e'.
# Il motore dice quali interfacce sono pronte davvero; l'elenco e' l'interfaccia "ldap", che offre il login.
# Chi la offre risponde al nome "takit-elenco", porta 3389, e lascia tra i segreti la password dell'utente
# di servizio. Senza elenco il TAK Server resta con gli utenti scritti nel suo file, com'e' appena installato.
DA_RIAVVIARE="$TAKIT_DATI/nucleo-tak/da-riavviare"     # lo lascia chi cambia la configurazione a server acceso
elenco_pronto() {
  case " ${TAKIT_INTERFACCE_PRONTE:-} " in *" ldap "*) [ -n "$PASS_ELENCO" ] ;; *) return 1 ;; esac
}
# La configurazione dice gia' di leggere utenti e password dall'elenco?
elenco_in_uso() {
  grep -Eq '<auth\b[^>]*\bdefault="ldap"' "$APERTO/tak/CoreConfig.xml" 2>/dev/null
}
# Scrive nella configurazione da dove leggere utenti e gruppi (servizi/elenco.py). Si puo' rilanciare.
scrivi_l_elenco() {
  if ! elenco_pronto; then
    if elenco_in_uso; then
      echo "  ✔ utenti e gruppi: dall'elenco del login (gia' scritto nella configurazione)"
    else
      echo "  - utenti e gruppi: su questo server non c'e' un login con l'elenco; restano quelli del TAK Server"
    fi
    return 0
  fi
  local esito
  esito=$(PASS_ELENCO="$PASS_ELENCO" python3 "$(dirname "${BASH_SOURCE[0]}")/elenco.py" "$APERTO/tak/CoreConfig.xml") \
    || { echo "$esito"; return 1; }
  if [ "$esito" = "cambiata" ]; then
    echo "  ✔ utenti e gruppi: da adesso il TAK Server li legge dall'elenco del login"
    # a server acceso la configurazione nuova vale solo dopo un riavvio: lo fa il passo dopo l'accensione
    if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" = "true" ]; then : > "$DA_RIAVVIARE"; fi
  else
    echo "  ✔ utenti e gruppi: dall'elenco del login"
  fi
}

# I file di costruzione del pacchetto sono scritti per BuildKit, il costruttore attuale di Docker. Con quello
# vecchio il database non nasce: dopo la riga "VOLUME" butta via quello che viene scritto in quella cartella,
# e "initdb" si ferma con "Operation not permitted" (visto in laboratorio il 17/11/2026). Su Ubuntu BuildKit
# arriva con il pacchetto "docker-buildx", che l'installazione mette da sola.
serve_buildkit() {
  if ! "$D" buildx version >/dev/null 2>&1; then
    echo "ERRORE: su questo server manca il costruttore di immagini che il pacchetto del TAK Server richiede."
    echo "  Si mette una volta sola, dal terminale del server, con:  apt-get install -y docker-buildx"
    echo "  Poi si preme di nuovo Installa."
    exit 1
  fi
}

# Costruisce un'immagine. Quello che Docker scrive (migliaia di righe) finisce in un file; sullo schermo
# arriva solo se va male, e solo la fine, che e' dove sta scritto il motivo.
# Se il motivo e' un guaio noto delle immagini del TAK Server (pacchetto_tak.py, rimedi presi da infra-TAK), il file di
# costruzione si corregge e si riprova una volta: altrimenti i file del pacchetto restano come li pubblica tak.gov.
costruzione() {   # nome del registro, poi gli argomenti di "docker build" (con -f il file di costruzione)
  local registro="$REGISTRI/$1.log"; shift
  local file="" prossimo="" a corretti
  for a in "$@"; do
    if [ -n "$prossimo" ]; then file=$a; prossimo=""; fi
    [ "$a" = "-f" ] && prossimo=si
  done
  if DOCKER_BUILDKIT=1 "$D" build --progress=plain "$@" > "$registro" 2>&1; then return 0; fi
  if [ -n "$file" ] && corretti=$(python3 "$(dirname "${BASH_SOURCE[0]}")/pacchetto_tak.py" rimedi "$registro" "$file"); then
    echo "  la costruzione si e' fermata su un guaio noto: lo correggo e riprovo"
    echo "$corretti"
    cp "$registro" "$registro.primo-tentativo" 2>/dev/null || true
    if DOCKER_BUILDKIT=1 "$D" build --progress=plain "$@" > "$registro" 2>&1; then return 0; fi
  fi
  echo "ERRORE: la costruzione non e' riuscita. Ultime righe (il resto e' in $registro):"
  tail -n 45 "$registro" | nascondi
  return 1
}

# Gli stessi permessi che da' il file di costruzione: dentro il contenitore lavora l'utente "tak" (1001).
# La cartella dei registri deve esistere prima dell'avvio: il server ci scrive dal primo istante.
permessi_del_pacchetto() {
  mkdir -p "$APERTO/tak/logs"
  find "$APERTO/tak" -type d -exec chmod u+rwx {} +
  find "$APERTO/tak" -type f -exec chmod u+rw {} +
  find "$APERTO/tak" -type f -name "*.sh" -exec chmod u+rx {} +
  if [ "$(id -u)" -eq 0 ]; then chown -R 1001:0 "$APERTO/tak"; fi
}

# ---- I dati dell'autorita' di certificazione: li scrive l'amministratore nella console, prima di installare.
# Riempie le variabili AUT_*; se qualcosa non va torna 1 e lascia il motivo in AUT_DIFETTO.
RE_TESTO_AUT='^[A-Za-z0-9]([A-Za-z0-9 .-]{0,62}[A-Za-z0-9.])?$'
RE_NOME_AUT='^[A-Za-z0-9][A-Za-z0-9-]{4,39}$'
dati_dell_autorita() {
  AUT_ORG=${TAKIT_RISPOSTA_ORGANIZZAZIONE:-}; AUT_UNITA=${TAKIT_RISPOSTA_UNITA:-}; AUT_CITTA=${TAKIT_RISPOSTA_CITTA:-}
  AUT_REGIONE=${TAKIT_RISPOSTA_REGIONE:-}; AUT_PAESE=${TAKIT_RISPOSTA_PAESE:-}
  AUT_RADICE=${TAKIT_RISPOSTA_RADICE:-}; AUT_INTERMEDIA=${TAKIT_RISPOSTA_INTERMEDIA:-}
  AUT_DIFETTO=""
  if [ -z "${TAKIT_DOMINIO:-}" ]; then
    AUT_DIFETTO="manca il dominio del server: senza, il certificato del server non puo' portare il suo nome."; return 1
  fi
  local v
  for v in "$AUT_ORG" "$AUT_UNITA" "$AUT_CITTA" "$AUT_REGIONE"; do
    if ! [[ $v =~ $RE_TESTO_AUT ]]; then
      AUT_DIFETTO="mancano o non sono validi i dati dell'autorita' di certificazione (organizzazione, unita', citta', regione): si scrivono nella console, nella pagina del TAK Server."
      return 1
    fi
  done
  if ! [[ $AUT_PAESE =~ ^[A-Z]{2}$ ]]; then
    AUT_DIFETTO="il paese dell'autorita' di certificazione deve essere una sigla di due lettere (per l'Italia IT)."; return 1
  fi
  if ! [[ $AUT_RADICE =~ $RE_NOME_AUT ]] || ! [[ $AUT_INTERMEDIA =~ $RE_NOME_AUT ]]; then
    AUT_DIFETTO="i nomi dell'autorita' radice e dell'intermedia devono essere senza spazi, da 5 a 40 caratteri."; return 1
  fi
  if [ "${AUT_RADICE,,}" = "${AUT_INTERMEDIA,,}" ]; then
    AUT_DIFETTO="l'autorita' intermedia deve avere un nome diverso dalla radice."; return 1
  fi
  # con il nome dell'intermedia gli script del pacchetto chiamano dei file: questi nomi ne coprirebbero altri
  case "${AUT_INTERMEDIA,,}" in
    takserver|admin|root-ca|ca-trusted|fed-truststore|takit-servizi)
      AUT_DIFETTO="l'autorita' intermedia non puo' chiamarsi \"$AUT_INTERMEDIA\": e' un nome che il TAK Server usa gia'."; return 1 ;;
  esac
  return 0
}

nome_comune() { openssl x509 -in "$1" -noout -subject -nameopt multiline 2>/dev/null | sed -n 's/^ *commonName *= *//p' | head -n 1; }
scadenza() {
  local s; s=$(openssl x509 -in "$1" -noout -enddate 2>/dev/null | sed 's/^notAfter=//') || return 0
  date -u -d "$s" '+%-d/%-m/%Y' 2>/dev/null || printf '%s' "$s"
}

# Che cosa c'e' sul disco: riempie C_RADICE e C_INTERMEDIA (vuota se i certificati sono firmati dalla radice).
autorita_sul_disco() {
  C_RADICE=""; C_INTERMEDIA=""
  [ -s "$FILES/root-ca.pem" ] && [ -s "$FILES/ca.pem" ] || return 1
  C_RADICE=$(nome_comune "$FILES/root-ca.pem")
  local firma; firma=$(nome_comune "$FILES/ca.pem")
  [ "$firma" = "$C_RADICE" ] || C_INTERMEDIA=$firma
  [ -n "$C_RADICE" ]
}
# Il deposito del certificato del server che c'e' sul disco: quello con il nome pubblico, oppure quello di prima.
deposito_del_server() {
  if [ -s "$FILES/$NOME_SERVER.jks" ]; then printf '%s' "$NOME_SERVER.jks"
  elif [ -s "$FILES/takserver.jks" ]; then printf 'takserver.jks'; fi
}

descrivi_autorita() {   # una riga che dice che cosa c'e' sul disco, dopo autorita_sul_disco
  if [ -n "${C_INTERMEDIA:-}" ]; then printf 'radice "%s", intermedia "%s"' "${C_RADICE:-sconosciuta}" "$C_INTERMEDIA"
  else printf 'radice "%s", nessuna intermedia' "${C_RADICE:-sconosciuta}"; fi
}

# I comandi della guida, nell'ordine, dentro il contenitore ufficiale dei certificati. I nomi arrivano
# dall'ambiente, non da questo testo. "echo y" risponde alla domanda di makeCert.sh sull'intermedia.
COMANDI_DELLA_GUIDA='
set -u
cd /tak/certs || exit 10
rm -rf files    # si parte da zero: nel contenitore non deve esserci nessun certificato di prima
./makeRootCa.sh --ca-name "$CA_NAME" || exit 11
echo y | ./makeCert.sh ca "$INTERMEDIA" || exit 12
./makeCert.sh server "$NOME_SERVER" || exit 13
./makeCert.sh client admin || exit 14
for f in root-ca.pem ca.pem "$NOME_SERVER.jks" admin.pem admin.key "truststore-$INTERMEDIA.jks" "$INTERMEDIA-signing.jks"; do
  [ -s "files/$f" ] || { echo "MANCA: $f"; exit 15; }
done
'

# Costruisce l'immagine ufficiale che crea i certificati. Non tocca nessun certificato: e' la parte lenta,
# e si fa per prima. Va chiamata dalla cartella del pacchetto aperto, dopo dati_dell_autorita.
costruisci_il_contenitore_dei_certificati() {
  command -v openssl >/dev/null 2>&1 || { echo "ERRORE: su questo server manca openssl."; return 1; }
  # i certificati che ci sono gia' (e le loro chiavi) non devono finire dentro questa immagine
  printf 'tak/certs/files\n' > docker/Dockerfile.ca.dockerignore
  # Guida, Appendice B: in cert-metadata.sh vanno scritti paese, regione, citta', organizzazione, unita'.
  # Il paese e' l'unico scritto fisso nel file; gli altri il file li prende dall'ambiente del contenitore.
  sed -i "s/^COUNTRY=.*/COUNTRY=$AUT_PAESE/" tak/certs/cert-metadata.sh
  grep -q "^COUNTRY=$AUT_PAESE\$" tak/certs/cert-metadata.sh || { echo "ERRORE: non riesco a scrivere il paese in cert-metadata.sh."; return 1; }
  # Guida, pacchetto hardened: l'immagine che crea i certificati, con gli argomenti che la guida elenca.
  echo "  costruisco il contenitore che crea i certificati (qualche minuto)..."
  costruzione certificati -t takit/tak-ca:corrente -f docker/Dockerfile.ca \
    --build-arg ARG_CA_NAME="$AUT_RADICE" --build-arg ARG_STATE="$AUT_REGIONE" \
    --build-arg ARG_CITY="$AUT_CITTA" --build-arg ARG_ORGANIZATIONAL_UNIT="$AUT_UNITA" . || return 1
}

# Crea autorita' radice, autorita' intermedia, certificato del server e dell'amministratore, con l'immagine
# appena costruita. Va chiamata quando in certs/files non c'e' nessun certificato.
crea_certificati() {
  if [ -e "$FILES/ca.pem" ]; then
    echo "ERRORE: ci sono gia' dei certificati: non li copro. Prima vanno messi da parte."
    return 1
  fi
  "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
  echo "  creo l'autorita' radice \"$AUT_RADICE\" e l'intermedia \"$AUT_INTERMEDIA\"..."
  # la password dei certificati e i dati passano dall'ambiente, non dalla riga di comando
  if ! CAPASS="$PASS_CERT" CA_NAME="$AUT_RADICE" INTERMEDIA="$AUT_INTERMEDIA" STATE="$AUT_REGIONE" CITY="$AUT_CITTA" \
       ORGANIZATION="$AUT_ORG" ORGANIZATIONAL_UNIT="$AUT_UNITA" NOME_SERVER="$NOME_SERVER" \
       "$D" run --name takit-tak-ca --entrypoint /bin/bash \
         -e CAPASS -e CA_NAME -e INTERMEDIA -e STATE -e CITY -e ORGANIZATION -e ORGANIZATIONAL_UNIT -e NOME_SERVER \
         takit/tak-ca:corrente -c "$COMANDI_DELLA_GUIDA" > "$REGISTRI/certificati-creazione.log" 2>&1; then
    echo "ERRORE: gli script del pacchetto non hanno creato i certificati. Ultime righe (il resto e' in $REGISTRI/certificati-creazione.log):"
    tail -n 25 "$REGISTRI/certificati-creazione.log" | nascondi
    "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
    return 1
  fi
  mkdir -p "$FILES"
  if ! "$D" cp takit-tak-ca:/tak/certs/files/. "$FILES/"; then
    echo "ERRORE: non riesco a prendere i certificati dal contenitore."
    "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
    return 1
  fi
  "$D" rm -f takit-tak-ca >/dev/null 2>&1 || true
  # la prova: sul disco ci sono proprio la radice e l'intermedia chieste, e l'intermedia e' quella che firma
  if ! autorita_sul_disco || [ "$C_RADICE" != "$AUT_RADICE" ] || [ "$C_INTERMEDIA" != "$AUT_INTERMEDIA" ]; then
    echo "ERRORE: i certificati creati non sono quelli attesi (radice \"${C_RADICE:-?}\", intermedia \"${C_INTERMEDIA:-nessuna}\")."
    echo "  Gli script di questo pacchetto si comportano in modo diverso da quelli della guida: va guardato a mano."
    return 1
  fi
  echo "  ✔ autorita' radice \"$C_RADICE\" (vale fino al $(scadenza "$FILES/root-ca.pem"))"
  echo "  ✔ autorita' intermedia \"$C_INTERMEDIA\" (vale fino al $(scadenza "$FILES/ca.pem")): firma server, amministratore e dispositivi"
  echo "  ✔ certificato del server (con il nome $NOME_SERVER) e certificato dell'amministratore creati"
}

# Scrive in CoreConfig.xml quello che la guida chiede: il deposito del server e quello delle autorita' di cui
# fidarsi (Appendice B, "Configure TAK Server Certificate"), la firma dei certificati chiesti dai dispositivi
# (Appendice C). Parte da quello che c'e' davvero sul disco. Si puo' rilanciare.
scrivi_configurazione() {
  [ -f "$APERTO/tak/CoreConfig.xml" ] || cp "$APERTO/tak/CoreConfig.example.xml" "$APERTO/tak/CoreConfig.xml"
  autorita_sul_disco || true
  local cambiata
  cambiata=$(PASS_DB="$PASS_DB" PASS_CERT="$PASS_CERT" C_INTERMEDIA="${C_INTERMEDIA:-}" AUT_ORG="${AUT_ORG:-}" AUT_UNITA="${AUT_UNITA:-}" \
    C_DEPOSITO="$(deposito_del_server)" python3 - "$APERTO/tak/CoreConfig.xml" <<'PY'
import os, re, sys
from xml.dom import minidom
from xml.sax.saxutils import quoteattr

percorso = sys.argv[1]
db, cert = os.environ["PASS_DB"], os.environ["PASS_CERT"]
intermedia, org, unita = os.environ["C_INTERMEDIA"], os.environ["AUT_ORG"], os.environ["AUT_UNITA"]
deposito = os.environ["C_DEPOSITO"]
with open(percorso, encoding="utf-8") as f:
    testo = prima = f.read()


def vivi(regola, testo, da=0, fino=None):
    """Le corrispondenze che non stanno dentro un commento."""
    commenti = [m.span() for m in re.finditer(r"<!--.*?-->", testo, re.S)]
    fino = len(testo) if fino is None else fino
    return [m for m in re.finditer(regola, testo, re.S)
            if da <= m.start() < fino and not any(a <= m.start() < b for a, b in commenti)]


# la password del database
collegamenti = vivi(r'<connection\s[^>]*?password="[^"]*"', testo)
if not collegamenti:
    sys.exit("ERRORE: nella configurazione non trovo il collegamento al database")
m = collegamenti[0]
testo = testo[:m.start()] + re.sub(r'password="[^"]*"', lambda _: f'password="{db}"', m.group(0), count=1) + testo[m.end():]
# la password di fabbrica dei certificati, ovunque compaia
testo = testo.replace("atakatak", cert)

if intermedia:
    # Appendice B: il deposito delle autorita' di cui il server si fida. Con l'intermedia e' il suo.
    sicurezza = vivi(r"<security\b[^>]*>", testo)
    fine = testo.find("</security>", sicurezza[0].end()) if sicurezza else -1
    tls = vivi(r"<tls\b[^>]*>", testo, sicurezza[0].end(), fine) if fine > 0 else []
    if not tls:
        sys.exit("ERRORE: nella configurazione non trovo la voce <tls> dentro <security>")
    m = tls[0]
    voce, quante = re.subn(r'(truststoreFile="[^"]*?)truststore-[^"/]*\.jks(")',
                           lambda x: f"{x.group(1)}truststore-{intermedia}.jks{x.group(2)}", m.group(0), count=1)
    # ... e il deposito del certificato del server, con il nome che ha davvero sul disco
    voce, quanti = re.subn(r'(keystoreFile="[^"]*?)[^"/]+\.jks(")',
                           lambda x: f"{x.group(1)}{deposito}{x.group(2)}", voce, count=1) if deposito else (voce, 0)
    if quante != 1 or quanti != 1:
        sys.exit("ERRORE: la voce <tls> della configurazione non è fatta come nella guida: non la tocco")
    testo = testo[:m.start()] + voce + testo[m.end():]
    # Appendice C: il server firma i certificati chiesti dai dispositivi, con il deposito dell'intermedia
    firma = f"""<certificateSigning CA="TAKServer">
        <certificateConfig>
            <nameEntries>
                <nameEntry name="O" value={quoteattr(org)}/>
                <nameEntry name="OU" value={quoteattr(unita)}/>
            </nameEntries>
        </certificateConfig>
        <TAKServerCAConfig keystore="JKS" keystoreFile="certs/files/{intermedia}-signing.jks" keystorePass="{cert}" validityDays="730" signatureAlg="SHA256WithRSA"/>
    </certificateSigning>"""
    presenti = vivi(r"<certificateSigning\b.*?</certificateSigning>", testo)
    if presenti:
        m = presenti[0]
        testo = testo[:m.start()] + firma + testo[m.end():]
    else:
        chiusure = vivi(r"</Configuration>", testo)
        if not chiusure:
            sys.exit("ERRORE: la configurazione non finisce con </Configuration>")
        m = chiusure[-1]
        testo = testo[:m.start()] + "    " + firma + "\n\n" + testo[m.start():]

# La federazione (dal 20/11/2026): il server federato si presenta con il certificato del server, quello con il nome vero.
# Il file di esempio scrive takserver.jks, che qui non c'e': con la federazione accesa il TAK Server non partirebbe
# la sua parte di federazione. Si scrive il deposito che c'e' sul disco, come per la voce <tls> di <security>.
if deposito:
    federazione = vivi(r"<federation-server\b[^>]*>", testo)
    fine = testo.find("</federation-server>", federazione[0].end()) if federazione else -1
    tls = vivi(r"<tls\b[^>]*>", testo, federazione[0].end(), fine) if fine > 0 else []
    if tls:
        m = tls[0]
        voce = re.sub(r'(keystoreFile="[^"]*?)[^"/]+\.jks(")', lambda x: f"{x.group(1)}{deposito}{x.group(2)}", m.group(0), count=1)
        testo = testo[:m.start()] + voce + testo[m.end():]

if testo != prima:
    try:
        minidom.parseString(testo.encode("utf-8"))
    except Exception as e:      # meglio non scrivere niente che scrivere un file che il server non legge
        sys.exit(f"ERRORE: la configurazione cambiata non sarebbe più un file valido ({e}): non la scrivo")
    with open(percorso + ".nuovo", "w", encoding="utf-8") as f:
        f.write(testo)
    os.replace(percorso + ".nuovo", percorso)
    print("cambiata")
PY
) || return 1
  # Cambiata a server acceso: il TAK Server la rilegge solo ripartendo, e intanto potrebbe riscriverla con quella che ha
  # in memoria. La fa ripartire una volta il passo dopo l'accensione, come per l'elenco del login.
  if [ "$cambiata" = "cambiata" ] && [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" = "true" ]; then
    : > "$DA_RIAVVIARE"
  fi
  if [ -n "${C_INTERMEDIA:-}" ]; then
    echo "  ✔ configurazione scritta: password, autorita' intermedia \"$C_INTERMEDIA\" come firma, certificati per i dispositivi validi 730 giorni"
  else
    echo "  ✔ password del database e dei certificati scritte nella configurazione"
  fi
}

# Aspetta che il TAK Server risponda sulla sua porta 8443; se non ce la fa, dice perche'.
aspetta_il_server() {
  local pronto=""
  for _ in $(seq 1 90); do
    if (exec 3<>"/dev/tcp/127.0.0.1/${TAKIT_PORTA_DEL_SERVER:-8443}") 2>/dev/null; then pronto=si; break; fi
    if [ "$("$D" inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then break; fi
    sleep 5
  done
  if [ -z "$pronto" ]; then
    echo "ERRORE: il TAK Server non risponde sulla porta 8443. Ultime righe del suo registro:"
    "$D" logs --tail 25 "$SERVER" 2>&1 | nascondi || true
    return 1
  fi
}
