#!/usr/bin/env bash
# Da' a Node-RED il certificato di un programma per il TAK Server, nei file che Node-RED sa leggere.
# Riceve tre righe: il nome del programma, il canale, che cosa fa nel canale (scrive, legge, scrive e legge).
#
# Il programma lo crea e lo registra il TAK Server come con "Crea il certificato per un programma" (pagina del
# TAK Server), con lo stesso file (moduli/nucleo-tak/servizi/programmi.sh): script ufficiale del pacchetto,
# comando della guida, un solo canale, mai amministratore. In piu', invece di un file .p12 da scaricare:
#   - mette nella cartella /certs di Node-RED <nome>.pem (il certificato), <nome>.key (la chiave, senza password:
#     il nodo TLS di Node-RED non sa aprire un .p12) e ca.pem (le autorita' con cui riconoscere il TAK Server);
#   - la chiave la legge solo l'utente di Node-RED, e Node-RED vede la cartella in sola lettura.
# Sul server takit di prima questo voleva dire tre comandi openssl nel terminale.
# Se il programma esiste gia' (fatto da questa console) gli rimette il canale scritto adesso e rifa' i file.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"          # chi offre l'interfaccia tak-dati: il TAK Server
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
source "$QUI/../servizi/comune.sh"
umask 077

IFS= read -r NOME || true
IFS= read -r CANALE || true
IFS= read -r COSA || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

cosa=$(printf '%s' "${COSA:-}" | tr 'A-Z' 'a-z' | tr -s ' ' | sed 's/^ //; s/ $//')
case "$cosa" in
  scrive|scrivere|manda|solo\ scrive) DIREZIONE=scrive ;;
  legge|leggere|riceve|solo\ legge) DIREZIONE=legge ;;
  "scrive e legge"|"legge e scrive"|"tutti e due"|entrambi|tutte\ e\ due) DIREZIONE=entrambi ;;
  *) fine "alla domanda \"Che cosa fa nel canale\" rispondi scrive, legge oppure scrive e legge." \
       "Un flusso che porta sulla mappa dati di un altro sistema scrive; uno che porta altrove i dati della mappa legge." ;;
esac
nome_libero_per_un_programma "${NOME:-}" || fine "$PROGRAMMA_DIFETTO"
canale_del_programma_valido "${CANALE:-}" || fine "$PROGRAMMA_DIFETTO" \
  "Per un gruppo del portale che si chiama \"tak_Elicotteri\" il canale è \"Elicotteri\"."
command -v openssl >/dev/null 2>&1 || fine "su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."
[ -s "$FILES/ca.pem" ] || fine "non trovo l'autorità del TAK Server: il TAK Server è installato?"

case "$DIREZIONE" in scrive) detto="scrive (senza leggere)" ;; legge) detto="legge (senza scrivere)" ;; *) detto="legge e scrive" ;; esac
echo "== Certificato per il programma \"$NOME\", per Node-RED"
if certificato_del_programma_presente "$NOME" && [ -f "$PROGRAMMI/$NOME" ]; then
  echo "  il programma esiste già: rifaccio i suoi file per Node-RED"
fi
crea_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"
echo "  lo registro nel TAK Server, nel canale \"$CANALE\": $detto..."
registra_il_programma "$NOME" "$CANALE" "$DIREZIONE" flussi || fine "$PROGRAMMA_DIFETTO" \
  "Premi di nuovo il pulsante con lo stesso nome: il certificato c'è già, riprova solo la registrazione."

echo "  preparo i file per Node-RED..."
mkdir -p "$CERTIFICATI" && chmod 700 "$CERTIFICATI" || fine "non riesco a creare la cartella dei certificati di Node-RED."
tmp="$CERTIFICATI/.$NOME.nuovo"
rm -rf "$tmp"; mkdir -m 700 "$tmp" || fine "non riesco a preparare i file per Node-RED."
if ! VECCHIA="$PASS_CERT" openssl pkey -in "$FILES/$NOME.key" -passin env:VECCHIA -out "$tmp/$NOME.key" 2>/dev/null; then
  rm -rf "$tmp"; fine "non riesco a togliere la password alla chiave del programma."
fi
openssl x509 -in "$FILES/$NOME.pem" -out "$tmp/$NOME.pem" 2>/dev/null || { rm -rf "$tmp"; fine "il certificato del programma non si legge."; }
# le autorita' per riconoscere il TAK Server: quella che firma e, se c'e', la radice
cat "$FILES/ca.pem" > "$tmp/ca.pem"
[ -s "$FILES/root-ca.pem" ] && cat "$FILES/root-ca.pem" >> "$tmp/ca.pem"
# la chiave e' proprio quella del certificato?
chiave=$(openssl pkey -in "$tmp/$NOME.key" -pubout 2>/dev/null | openssl sha256 2>/dev/null)
certificato=$(openssl x509 -in "$tmp/$NOME.pem" -noout -pubkey 2>/dev/null | openssl sha256 2>/dev/null)
if [ -z "$chiave" ] || [ "$chiave" != "$certificato" ]; then
  rm -rf "$tmp"; fine "la chiave non corrisponde al certificato del programma: non la do a Node-RED."
fi
chmod 400 "$tmp/$NOME.key"; chmod 444 "$tmp/$NOME.pem" "$tmp/ca.pem"
di_node_red "$tmp/$NOME.key" "$tmp/$NOME.pem" "$tmp/ca.pem" "$CERTIFICATI"
mv -f "$tmp/$NOME.pem" "$CERTIFICATI/$NOME.pem" && mv -f "$tmp/$NOME.key" "$CERTIFICATI/$NOME.key" \
  && mv -f "$tmp/ca.pem" "$CERTIFICATI/ca.pem" || { rm -rf "$tmp"; fine "non riesco a mettere i file nella cartella di Node-RED."; }
rmdir "$tmp" 2>/dev/null || rm -rf "$tmp"

echo
echo "== In breve"
echo "✔ Node-RED ha il certificato del programma \"$NOME\", valido fino al $(scadenza "$CERTIFICATI/$NOME.pem")."
echo "✔ Nel TAK Server il programma $detto nel solo canale \"$CANALE\". Non è amministratore."
echo "== Come si usa in Node-RED"
echo "  Nel nodo che parla con il TAK Server (per esempio \"tcp out\"): Host $NOME_TAK, Port 8089,"
echo "  \"Use secure connection (SSL/TLS)\" acceso. Nella sua configurazione TLS, con \"Use key and certificates"
echo "  from local files\":"
echo "    Certificate      /certs/$NOME.pem"
echo "    Private Key      /certs/$NOME.key"
echo "    Passphrase       (vuota)"
echo "    CA Certificate   /certs/ca.pem"
echo "    Server Name      $NOME_TAK"
echo "    \"Verify server certificate\" acceso."
echo "  I volontari vedono quello che il programma scrive se, nel portale, sono in un gruppo che porta a \"$CANALE\"."
echo "  Il nome \"$NOME\" non deve essere quello di un utente del portale: il TAK Server gli darebbe i canali di quell'utente."
exit 0
