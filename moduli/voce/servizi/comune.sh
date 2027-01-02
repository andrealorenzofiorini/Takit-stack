# Pezzo comune ai file del modulo Voce (Mumble). Da solo non fa nulla: lo legge con "source" chi lo usa, dopo aver
# controllato che TAKIT_DATI, TAKIT_SEGRETI e TAKIT_DOMINIO ci siano.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-voce-1
ACCESSI=takit-voce-accessi-1
IMMAGINE_ACCESSI=takit/voce-accessi:corrente
PORTA=${TAKIT_PROVA_PORTA_VOCE:-64738}            # quella di servizi/compose.yaml; le prove la cambiano
DATI_VOCE="$TAKIT_DATI/voce/dati"
IMPOSTAZIONI="$TAKIT_DATI/voce/impostazioni"
DAL_TAK="$TAKIT_DATI/voce/dal-tak"
STATO_VOCE="$TAKIT_DATI/voce/stato"
PER_I_SERVIZI="$TAKIT_DATI/nucleo-tak/per-i-servizi"
UTENTE_MUMBLE=10000                               # l'utente dell'immagine ufficiale
UTENTE_ACCESSI=10001                              # quello di voce-accessi in servizi/compose.yaml
# Lo stesso nome del TAK Server: il certificato pubblico c'e' gia', nel DNS non serve niente di nuovo, e le app che
# cercano la voce accanto al TAK Server (X Voice di OmniTAK) usano proprio questo nome.
NOME_VOCE="takserver.${TAKIT_DOMINIO:-}"
QUI_VOCE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "${1:-$CONTENITORE}" 2>/dev/null)" = "true" ]; }
scadenza() { date -u -d "$(openssl x509 -in "$1" -noout -enddate 2>/dev/null | cut -d= -f2)" '+%-d/%-m/%Y' 2>/dev/null; }
di() { if [ "$(id -u)" -eq 0 ]; then chown "$1:$1" "${@:2}"; fi; }      # di UTENTE FILE...
del_server() { di "$UTENTE_MUMBLE" "$@"; }

# Il programma che bussa al server della voce come un telefono.
mumble() { python3 -I "$QUI_VOCE/mumble.py" "$1" --porta "$PORTA" --nome "$NOME_VOCE"; }

# Che cosa dice chi controlla gli accessi (accessi.py stato). Esce con 1 se la voce non puo' funzionare.
stato_degli_accessi() {
  local detto codice
  detto=$("$D" exec "$ACCESSI" python3 -B /programma/accessi.py stato 2>/dev/null); codice=$?
  printf '%s\n' "${detto:-ERRORE il controllo degli accessi è spento}"
  return "$codice"
}

aspetta_gli_accessi() {
  local _
  for _ in $(seq 1 "${TAKIT_ATTESA_ACCESSI:-60}"); do
    ACCESSI_DETTO=$(stato_degli_accessi) && return 0
    sleep 1
  done
  return 1
}

aspetta_la_voce() {
  local _
  for _ in $(seq 1 "${TAKIT_ATTESA_VOCE:-30}"); do
    mumble risponde >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

# Fa rileggere a Mumble il certificato (segnale USR1), senza scollegare nessuno. Il segnale parte da dentro il contenitore e
# non con "docker kill --signal": dopo quel comando Docker considera il contenitore fermato a mano, qualunque sia il
# segnale, e al riavvio del server non lo riaccende piu' (visto il 2/1/2027, con Docker 29). Chi e' rimasto segnato cosi'
# torna a posto al primo "docker restart": lo fa servizi/dopo.sh.
rileggi_il_certificato() { "$D" exec "$CONTENITORE" sh -c 'kill -USR1 1' >/dev/null 2>&1; }

# Copia nelle impostazioni il certificato pubblico piu' recente dell'ingresso, se e' diverso da quello in uso.
# Lascia in CERTIFICATO_CAMBIATO "si" se l'ha cambiato. Esce con 1 se l'ingresso non ne ha uno.
prendi_il_certificato() {
  local crt="" chiave _
  CERTIFICATO_CAMBIATO=""
  for _ in $(seq 1 "${TAKIT_ATTESA_CERTIFICATO:-1}"); do
    crt=$(ls -t "${TAKIT_CERTIFICATI_PUBBLICI:-}"/*/"$NOME_VOCE"/"$NOME_VOCE".crt 2>/dev/null | head -n 1 || true)
    [ -n "$crt" ] && break
    sleep 5
  done
  chiave="${crt%.crt}.key"
  [ -n "$crt" ] && [ -s "$crt" ] && [ -s "$chiave" ] || return 1
  if cmp -s "$crt" "$IMPOSTAZIONI/certificato.pem" && cmp -s "$chiave" "$IMPOSTAZIONI/chiave.pem"; then return 0; fi
  # l'ingresso puo' averli appena cambiati: si copiano solo se la chiave e' davvero quella del certificato
  [ "$(openssl x509 -in "$crt" -noout -pubkey 2>/dev/null)" = "$(openssl pkey -in "$chiave" -pubout 2>/dev/null)" ] || return 1
  ( umask 077
    cp "$crt" "$IMPOSTAZIONI/.certificato.nuovo" && cp "$chiave" "$IMPOSTAZIONI/.chiave.nuova" ) || return 1
  del_server "$IMPOSTAZIONI/.certificato.nuovo" "$IMPOSTAZIONI/.chiave.nuova" || return 1
  mv -f "$IMPOSTAZIONI/.chiave.nuova" "$IMPOSTAZIONI/chiave.pem" \
    && mv -f "$IMPOSTAZIONI/.certificato.nuovo" "$IMPOSTAZIONI/certificato.pem" || return 1
  CERTIFICATO_CAMBIATO=si
}

# Quello che serve per riconoscere i certificati TAK: l'autorita' che li firma e il certificato con cui chiedere al TAK
# Server quali sono revocati (interfaccia "tak-api"). accessi.py li rilegge da se'.
prendi_dal_tak() {
  local password
  password=$(segreto TAK_SERVIZI_PASSWORD)
  [ -s "$PER_I_SERVIZI/ca.pem" ] && [ -s "$PER_I_SERVIZI/takit-servizi.p12" ] && [ -n "$password" ] || return 1
  ( umask 077
    cp "$PER_I_SERVIZI/ca.pem" "$DAL_TAK/.ca.nuovo" \
      && P="$password" openssl pkcs12 -in "$PER_I_SERVIZI/takit-servizi.p12" -passin env:P -nodes -out "$DAL_TAK/.servizi.nuovo" 2>/dev/null ) || return 1
  di "$UTENTE_ACCESSI" "$DAL_TAK/.ca.nuovo" "$DAL_TAK/.servizi.nuovo" \
    && mv -f "$DAL_TAK/.ca.nuovo" "$DAL_TAK/ca.pem" && mv -f "$DAL_TAK/.servizi.nuovo" "$DAL_TAK/servizi.pem"
}

# L'immagine di voce-accessi. Si rifa' se cambia la sua ricetta e, per gli aggiornamenti di Ubuntu, dopo trenta giorni.
costruisci_gli_accessi() {
  local ricetta fatta nata registro="$TAKIT_DATI/voce/immagine.log"
  ricetta=$(sha256sum "$QUI_VOCE/accessi/Dockerfile" | cut -c1-16)
  fatta=$("$D" image inspect -f '{{index .Config.Labels "org.takit.ricetta"}}' "$IMMAGINE_ACCESSI" 2>/dev/null) || fatta=""
  nata=$("$D" image inspect -f '{{index .Config.Labels "org.takit.nata"}}' "$IMMAGINE_ACCESSI" 2>/dev/null) || nata=0
  if [ "$fatta" = "$ricetta" ] && [ $(( $(date +%s) - ${nata:-0} )) -lt 2592000 ]; then return 0; fi
  echo "  costruzione del controllo degli accessi (uno o due minuti)..."
  if "$D" build --pull --no-cache -t "$IMMAGINE_ACCESSI" --label "org.takit.ricetta=$ricetta" --label "org.takit.nata=$(date +%s)" \
       "$QUI_VOCE/accessi" > "$registro" 2>&1; then return 0; fi
  if [ "$fatta" = "$ricetta" ]; then echo "  ! aggiornamento non riuscito: resta l'immagine precedente"; return 0; fi
  tail -n 15 "$registro" | cut -c1-220 | sed 's/^/    /'
  return 1
}

# Il file delle impostazioni di Mumble. Lo riscrive ogni installazione.
scrivi_le_impostazioni() {
  local comandi nuovo="$IMPOSTAZIONI/.mumble.ini.nuovo"
  comandi=$(segreto VOCE_COMANDI_PASSWORD)
  [ -n "$comandi" ] || { echo "ERRORE: tra i segreti manca VOCE_COMANDI_PASSWORD."; return 1; }
  ( umask 077; cat > "$nuovo" ) <<FINE || return 1
; Scritto dallo stack a ogni installazione: le modifiche fatte a mano si perdono.
database=/data/mumble-server.sqlite
port=64738
sslCert=/impostazioni/certificato.pem
sslKey=/impostazioni/chiave.pem
welcometext=""
registerName="Voce"
users=100
; 72 kbit/s a persona: voce chiara, e basta una rete cellulare modesta
bandwidth=72000
opusthreshold=0
; fuori dal collegamento non si dice niente (quante persone ci sono)
allowping=false
bonjour=false
; chi entra lo decide voce-accessi, dall'interfaccia di comando; se non risponde non entra nessuno
ice="tcp -h mumble-comandi -p 6502"
icesecretread="$comandi"
icesecretwrite="$comandi"
forceExternalAuth=true
; niente registro nel database: il registro e' quello di Docker
logfile=
logdays=-1
; si ferma per due minuti un indirizzo che apre piu' di 150 collegamenti in due minuti: chi prova password a caso.
; Mumble conta anche quelli riusciti (con autobanSuccessfulConnections=false non conta nemmeno le password sbagliate:
; provato sulla 1.5.939), quindi il limite e' alto: una squadra intera puo' uscire dallo stesso indirizzo.
autobanAttempts=150
autobanTimeframe=120
autobanTime=120
FINE
  del_server "$nuovo" && mv -f "$nuovo" "$IMPOSTAZIONI/mumble.ini"
}
