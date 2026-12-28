# Pezzo comune ai file del modulo Voce (Mumble). Da solo non fa nulla: lo legge con "source" chi lo usa, dopo aver
# controllato che TAKIT_DATI, TAKIT_SEGRETI e TAKIT_DOMINIO ci siano.

D=${TAKIT_DOCKER:-docker}
CONTENITORE=takit-voce-1
PORTA=${TAKIT_PROVA_PORTA_VOCE:-64738}            # quella di servizi/compose.yaml; le prove la cambiano
DATI_VOCE="$TAKIT_DATI/voce/dati"
IMPOSTAZIONI="$TAKIT_DATI/voce/impostazioni"
UTENTE_MUMBLE=10000                               # l'utente dell'immagine ufficiale
# Lo stesso nome del TAK Server: il certificato pubblico c'e' gia', nel DNS non serve niente di nuovo, e le app che
# cercano la voce accanto al TAK Server (X Voice di OmniTAK) usano proprio questo nome.
NOME_VOCE="takserver.${TAKIT_DOMINIO:-}"
QUI_VOCE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" | head -n 1; }
acceso() { [ "$("$D" inspect -f '{{.State.Running}}' "$CONTENITORE" 2>/dev/null)" = "true" ]; }
scadenza() { date -u -d "$(openssl x509 -in "$1" -noout -enddate 2>/dev/null | cut -d= -f2)" '+%-d/%-m/%Y' 2>/dev/null; }
del_server() { if [ "$(id -u)" -eq 0 ]; then chown "$UTENTE_MUMBLE:$UTENTE_MUMBLE" "$@"; fi; }

# Il programma che parla con il server della voce. Le password passano dall'ambiente, mai dalla riga di comando.
mumble() {
  VOCE_PASSWORD=$(segreto VOCE_PASSWORD) VOCE_AMMINISTRATORE_PASSWORD=$(segreto VOCE_AMMINISTRATORE_PASSWORD) \
    python3 -I "$QUI_VOCE/mumble.py" "$1" --porta "$PORTA" --nome "$NOME_VOCE" "${@:2}"
}

aspetta_la_voce() {
  local _
  for _ in $(seq 1 "${TAKIT_ATTESA_VOCE:-30}"); do
    mumble risponde >/dev/null 2>&1 && return 0
    sleep 1
  done
  return 1
}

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

# Il file delle impostazioni di Mumble. Lo riscrivono l'installazione e "Cambia la password della voce".
scrivi_le_impostazioni() {
  local password nuovo="$IMPOSTAZIONI/.mumble.ini.nuovo"
  password=$(segreto VOCE_PASSWORD)
  [ -n "$password" ] || { echo "ERRORE: tra i segreti manca la password della voce."; return 1; }
  ( umask 077; cat > "$nuovo" ) <<FINE || return 1
; Scritto dallo stack a ogni installazione: le modifiche fatte a mano si perdono.
database=/data/mumble-server.sqlite
port=64738
serverpassword="$password"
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
; niente interfaccia di comando e niente registro nel database: il registro e' quello di Docker
ice=
icesecretwrite=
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
