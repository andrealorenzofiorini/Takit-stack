# I programmi che si collegano al TAK Server con un certificato loro: un sensore, un ponte verso un altro sistema,
# un flusso di Node-RED. Da solo non fa nulla: lo legge con "source" chi lo usa, dopo comune.sh e per-i-servizi.sh.
# Lo usano i pulsanti del TAK Server ("Crea il certificato per un programma", "Togli l'accesso a un programma") e
# i moduli che usano l'interfaccia tak-dati e danno un certificato ai loro programmi (flussi: Node-RED).
#
# Un programma e' un certificato fatto dallo script ufficiale del pacchetto (./makeCert.sh client <nome>, nel
# contenitore ufficiale dei certificati, senza rete), firmato dall'autorita' intermedia di questo server, e
# registrato nel TAK Server con il comando della guida (UserManager.jar certmod, guida 18.3) in un solo canale:
#   -g   legge e scrive
#   -ig  solo scrive ("in group": puo' mandare messaggi nel canale)
#   -og  solo legge  ("out group": riceve i messaggi del canale)
# Il TAK Server da' a un certificato i gruppi del login se il suo nome e' un utente del login con dei gruppi;
# altrimenti quelli registrati qui (guida, 9.6). Per questo un programma non deve chiamarsi come un utente del
# portale. Non e' mai amministratore.
#
# Dal 9/12/2026 registra_il_programma accetta anche piu' canali ("Squadra, Direzione": la stessa opzione ripetuta,
# come dice la guida per usermod e certmod); lo usa la rete radio. Con un canale solo il comando e' quello di sempre.
#
# Ogni programma fatto da qui ha un file in $PROGRAMMI: il canale (riga 1; se sono piu' d'uno, separati da una
# virgola e uno spazio: un canale non puo' contenere virgole), che cosa fa nel canale (riga 2:
# entrambi, scrive, legge; manca nei programmi fatti fino al 20/11/2026, che leggono e scrivono) e chi l'ha
# chiesto (riga 3: vuota per il pulsante del TAK Server, "flussi" per Node-RED). "<nome>.tolto" accanto vuol dire
# che gli e' stato tolto l'accesso.

PROGRAMMI="$TAKIT_DATI/nucleo-tak/programmi"
RE_NOME_PROGRAMMA='^[A-Za-z][A-Za-z0-9-]{4,39}$'
RE_CANALE_PROGRAMMA='^[A-Za-z0-9][A-Za-z0-9 _.-]{0,62}$'
PROGRAMMA_DIFETTO=""

# Il nome va bene per un programma? Non uno dei nomi che il TAK Server o lo stack usano per se'.
nome_libero_per_un_programma() {
  local nome=$1 m radice intermedia
  PROGRAMMA_DIFETTO=""
  if ! [[ $nome =~ $RE_NOME_PROGRAMMA ]]; then
    PROGRAMMA_DIFETTO="il nome del programma deve avere da 5 a 40 caratteri, solo lettere senza accento, cifre e trattini, e cominciare con una lettera."
    return 1
  fi
  m=${nome,,}
  radice=${TAKIT_RISPOSTA_RADICE:-}; intermedia=${TAKIT_RISPOSTA_INTERMEDIA:-}
  if autorita_sul_disco; then
    [ -n "$radice" ] || radice=$C_RADICE
    [ -n "$intermedia" ] || intermedia=$C_INTERMEDIA
  fi
  case "$m" in
    admin|root|ca|user|takserver*|takit-*|letsencrypt*|truststore*|fed-truststore*|intermediate*)
      PROGRAMMA_DIFETTO="\"$nome\" è un nome che il TAK Server o lo stack usano già per sé: scegline un altro."; return 1 ;;
  esac
  if { [ -n "$radice" ] && [ "$m" = "${radice,,}" ]; } || { [ -n "$intermedia" ] && [ "$m" = "${intermedia,,}" ]; }; then
    PROGRAMMA_DIFETTO="\"$nome\" è un nome che il TAK Server o lo stack usano già per sé: scegline un altro."; return 1
  fi
  return 0
}

canale_del_programma_valido() {
  PROGRAMMA_DIFETTO=""
  [[ ${1:-} =~ $RE_CANALE_PROGRAMMA ]] && return 0
  PROGRAMMA_DIFETTO="il canale va scritto come si legge nel TAK Server: lettere senza accento, cifre, spazi, punti e trattini."
  return 1
}

# I dati che vanno nel certificato. Il pulsante del TAK Server riceve quelli scritti nella console all'installazione
# (TAKIT_RISPOSTA_*); il pulsante di un altro modulo non li riceve, e prende quelli dell'autorita' che firma, sul
# disco: sono gli stessi, e sono quelli che finiscono comunque nella catena del certificato.
dati_per_i_certificati() {
  dati_dell_autorita && return 0
  local soggetto v
  [ -s "$FILES/ca.pem" ] || return 1
  soggetto=$(openssl x509 -in "$FILES/ca.pem" -noout -subject -nameopt multiline 2>/dev/null) || return 1
  AUT_ORG=$(printf '%s\n' "$soggetto" | sed -n 's/^ *organizationName *= *//p' | head -n 1)
  AUT_UNITA=$(printf '%s\n' "$soggetto" | sed -n 's/^ *organizationalUnitName *= *//p' | head -n 1)
  AUT_CITTA=$(printf '%s\n' "$soggetto" | sed -n 's/^ *localityName *= *//p' | head -n 1)
  AUT_REGIONE=$(printf '%s\n' "$soggetto" | sed -n 's/^ *stateOrProvinceName *= *//p' | head -n 1)
  for v in "$AUT_ORG" "$AUT_UNITA" "$AUT_CITTA" "$AUT_REGIONE"; do
    if ! [[ $v =~ $RE_TESTO_AUT ]]; then
      AUT_DIFETTO="nell'autorità che firma non trovo organizzazione, unità, città e regione da mettere nel certificato."
      return 1
    fi
  done
  AUT_DIFETTO=""
  return 0
}

# C'e' gia' un certificato con questo nome? (anche fatto a mano: in quel caso non si tocca)
certificato_del_programma_presente() {
  [ -e "$FILES/$1.pem" ] || [ -e "$FILES/$1.key" ] || [ -e "$FILES/$1.p12" ]
}

# Crea il certificato del programma, se non c'e'. Se c'e' gia', deve essere di un programma fatto da qui.
crea_il_programma() {
  local nome=$1
  PROGRAMMA_DIFETTO=""
  if certificato_del_programma_presente "$nome"; then
    if [ ! -f "$PROGRAMMI/$nome" ]; then
      PROGRAMMA_DIFETTO="esiste già un certificato che si chiama \"$nome\" e non è stato creato da questo pulsante: scegli un altro nome."
      return 1
    fi
  else
    if ! dati_per_i_certificati; then
      PROGRAMMA_DIFETTO="non posso creare il certificato: $AUT_DIFETTO"; return 1
    fi
    if ! "$D" image inspect takit/tak-ca:corrente >/dev/null 2>&1; then
      if ! (cd "$APERTO" && costruisci_il_contenitore_dei_certificati); then
        PROGRAMMA_DIFETTO="non sono riuscito a preparare il contenitore dei certificati."; return 1
      fi
    fi
    mkdir -p "$REGISTRI"
    echo "  creo il certificato con lo script del pacchetto..."
    if ! CAPASS="$PASS_CERT" STATE="$AUT_REGIONE" CITY="$AUT_CITTA" ORGANIZATION="$AUT_ORG" \
         ORGANIZATIONAL_UNIT="$AUT_UNITA" NOME="$nome" \
         "$D" run --rm --network none --user 0:0 --entrypoint /bin/bash \
           -e CAPASS -e STATE -e CITY -e ORGANIZATION -e ORGANIZATIONAL_UNIT -e NOME \
           -v "$FILES:/tak/certs/files" takit/tak-ca:corrente -c "$COMANDO_DEL_CERTIFICATO" \
           > "$REGISTRI/certificato-programma.log" 2>&1; then
      tail -n 12 "$REGISTRI/certificato-programma.log" | nascondi
      PROGRAMMA_DIFETTO="lo script del pacchetto non ha creato il certificato. Le ultime righe sono qui sopra."; return 1
    fi
    permessi_del_pacchetto
  fi
  if [ ! -s "$FILES/$nome.pem" ] || [ ! -s "$FILES/$nome.key" ]; then
    PROGRAMMA_DIFETTO="il certificato di \"$nome\" non c'è, anche se lo script non ha dato errori."; return 1
  fi
  mkdir -p "$PROGRAMMI" && chmod 700 "$PROGRAMMI"
}

# I canali scritti in una riga ("Squadra, Direzione") diventano l'elenco CANALI_LETTI, senza spazi intorno e senza
# doppioni (maiuscole e minuscole contano come nel TAK Server, ma lo stesso nome scritto due volte e' uno). Da 1 a 10,
# ognuno scritto come un canale: altrimenti PROGRAMMA_DIFETTO dice perche' e restituisce 1.
CANALI_MASSIMI=10
canali_scritti() {
  local riga=${1:-} pezzo c gia
  local -a pezzi=()
  CANALI_LETTI=()
  PROGRAMMA_DIFETTO=""
  IFS=',' read -r -a pezzi <<< "$riga"
  for pezzo in "${pezzi[@]}"; do
    c=$(printf '%s' "$pezzo" | sed 's/^ *//; s/ *$//')
    canale_del_programma_valido "$c" || return 1
    for gia in "${CANALI_LETTI[@]}"; do
      [ "${gia,,}" = "${c,,}" ] && { PROGRAMMA_DIFETTO="il canale \"$c\" è scritto due volte."; return 1; }
    done
    CANALI_LETTI+=("$c")
  done
  if [ "${#CANALI_LETTI[@]}" -lt 1 ] || [ "${#CANALI_LETTI[@]}" -gt "$CANALI_MASSIMI" ]; then
    PROGRAMMA_DIFETTO="i canali devono essere da uno a $CANALI_MASSIMI."; return 1
  fi
}

# Registra il programma nel TAK Server, in uno o piu' canali; sostituisce i canali che aveva prima.
# registra_il_programma NOME CANALE[, CANALE...] [entrambi|scrive|legge] [chi]
registra_il_programma() {
  local nome=$1 canale=$2 direzione=${3:-entrambi} chi=${4:-} opzione comando registrato="" i
  local -a ambiente=()
  PROGRAMMA_DIFETTO=""
  case "$direzione" in
    entrambi) opzione=-g ;;
    scrive) opzione=-ig ;;
    legge) opzione=-og ;;
    *) PROGRAMMA_DIFETTO="non so che cosa vuol dire \"$direzione\" per un programma."; return 1 ;;
  esac
  canali_scritti "$canale" || return 1
  # il primo canale come sempre ($CANALE); gli altri con la stessa opzione ripetuta ($CANALE_2, $CANALE_3...)
  comando='cd /opt/tak && java -jar utils/UserManager.jar certmod '"$opzione"' "$CANALE"'
  ambiente=(-e NOME="$nome" -e CANALE="${CANALI_LETTI[0]}")
  for ((i = 1; i < ${#CANALI_LETTI[@]}; i++)); do
    comando="$comando $opzione \"\$CANALE_$((i + 1))\""
    ambiente+=(-e "CANALE_$((i + 1))=${CANALI_LETTI[$i]}")
  done
  comando="$comando"' "certs/files/$NOME.pem"'
  canale=$(printf '%s, ' "${CANALI_LETTI[@]}"); canale=${canale%, }
  for _ in 1 2 3; do
    if "$D" exec "${ambiente[@]}" "$SERVER" bash -c "$comando" >/dev/null 2>&1; then
      registrato=si; break
    fi
    sleep "${TAKIT_ATTESA_PARTI:-10}"
  done
  if [ -z "$registrato" ]; then
    PROGRAMMA_DIFETTO="il certificato è stato creato ma il TAK Server non l'ha registrato."; return 1
  fi
  mkdir -p "$PROGRAMMI" && chmod 700 "$PROGRAMMI"
  printf '%s\n%s\n%s\n' "$canale" "$direzione" "$chi" > "$PROGRAMMI/$nome"
  rm -f "$PROGRAMMI/$nome.tolto"          # se gli era stato tolto l'accesso, adesso e' rientrato
}

# Toglie al programma i canali nel TAK Server (UserManager.jar certmod -D). Non e' una revoca.
togli_il_programma() {
  local nome=$1
  PROGRAMMA_DIFETTO=""
  if ! "$D" exec -e NOME="$nome" "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -D "certs/files/$NOME.pem"' >/dev/null 2>&1; then
    PROGRAMMA_DIFETTO="il TAK Server non ha tolto il programma. Riprova tra un minuto; se resta così, prepara un rapporto per l'assistenza."
    return 1
  fi
  date +%s > "$PROGRAMMI/$nome.tolto"
}

# Che cosa fa un programma nel suo canale, da come l'ha scritto una persona nella console: mette DIREZIONE a scrive,
# legge o entrambi; se non si capisce, PROGRAMMA_DIFETTO dice perche' e restituisce 1.
direzione_scritta() {
  local cosa
  cosa=$(printf '%s' "${1:-}" | tr 'A-Z' 'a-z' | tr -s ' ' | sed 's/^ //; s/ $//')
  case "$cosa" in
    scrive|scrivere|manda|"solo scrive") DIREZIONE=scrive ;;
    legge|leggere|riceve|ascolta|"solo legge"|"solo ascolto") DIREZIONE=legge ;;
    "scrive e legge"|"legge e scrive"|"tutti e due"|"tutte e due"|entrambi) DIREZIONE=entrambi ;;
    *) PROGRAMMA_DIFETTO="alla domanda \"Che cosa fa nel canale\" rispondi scrive, legge oppure scrive e legge."; return 1 ;;
  esac
}

# Che cosa fa un programma nel suo canale, in parole.
cosa_fa_il_programma() {
  case "$(sed -n 2p "$PROGRAMMI/$1" 2>/dev/null)" in
    scrive) printf 'scrive' ;;
    legge) printf 'legge' ;;
    *) printf 'legge e scrive' ;;
  esac
}

# L'elenco dei programmi fatti da qui, una riga ciascuno.
elenco_dei_programmi() {
  local f n chi trovati=""
  for f in "$PROGRAMMI"/*; do
    [ -f "$f" ] || continue
    n=$(basename "$f"); case "$n" in *.tolto) continue ;; esac
    trovati=si
    chi=""
    [ "$(sed -n 3p "$f")" = "flussi" ] && chi=", per Node-RED"
    if [ -f "$f.tolto" ]; then echo "  - $n: accesso tolto$chi"
    else
      case "$(head -n 1 "$f")" in
        *,*) echo "  - $n: canali \"$(head -n 1 "$f" | sed 's/, /", "/g')\" ($(cosa_fa_il_programma "$n")$chi)" ;;
        *) echo "  - $n: canale \"$(head -n 1 "$f")\" ($(cosa_fa_il_programma "$n")$chi)" ;;
      esac
    fi
  done
  [ -n "$trovati" ] || echo "  (nessun programma creato da questa console)"
}
