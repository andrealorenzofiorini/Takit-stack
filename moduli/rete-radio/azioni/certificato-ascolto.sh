#!/usr/bin/env bash
# Il certificato con cui la rete radio parla con il TAK Server per i gateway di cui converte i dati.
# Riceve una riga: il canale, o piu' canali separati da una virgola (dal 9/12/2026: nella console si scelgono da un
# elenco, e ripremendo si cambiano; i canali di adesso sono quelli dell'ultima volta riuscita).
#
# Sono di due tipi. Dalla 1.27.0 di mesh2tak un gateway di questa rete puo' affidare la conversione al server (dalla
# 1.28.0 ogni gateway nuovo nasce cosi'): il Raspberry manda i pacchetti della radio, la rete radio li converte e
# parla lei con il TAK Server, e quello che dal TAK Server e' per le radio lo fa trasmettere al Raspberry. E dalla
# 1.23.0 c'e' il gateway "in ascolto", che lavora per un altro server e qui manda solo una copia dei pacchetti.
# In tutti e due i casi il convertitore ha bisogno di un certificato suo, uno per tutti i gateway.
# Lo crea e lo registra il TAK Server come con "Crea il certificato per un programma"
# (moduli/nucleo-tak/servizi/programmi.sh): script ufficiale del pacchetto, solo i canali scelti, mai amministratore.
# Poi lo passa a mesh2tak con il suo comando (certificato-convertitore), che lo mette dove lo legge solo il servizio
# dei convertitori. Si puo' premere di nuovo: rimette i canali scelti adesso, al posto di quelli di prima.
# Con piu' canali le radio compaiono in tutti, e alle radio va quello che si scrive in ognuno.
#
# Nel canale scrive e legge. Legge per due motivi. Primo: quello che dal TAK Server va alle radio (chat, segnaposti,
# allarmi) il convertitore lo riceve leggendo; con la sola scrittura, com'era fino alla alfa.55, dal TAK Server alle
# radio non arriverebbe niente. Secondo: deve sapere chi e' gia' collegato al TAK Server via internet, per non
# ripetere la copia arrivata dalla radio (un solo segnaposto per persona).
# Che cosa va in aria lo decide sempre il Raspberry (solo pacchetti TAK, solo il canale della squadra, un tetto di
# tempo radio suo). Per un gateway in ascolto il convertitore trasmette solo se quel gateway lo permette (mesh2tak
# dalla 1.30.0, sul Raspberry '--inoltro-trasmette=si'): altrimenti ascolta soltanto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"          # chi offre l'interfaccia tak-dati: il TAK Server
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
umask 077

NOME=rete-radio-ascolto
PROGRAMMA=${TAKIT_PROVA_RETE_RADIO:-/opt/mesh2tak-rete/rete_meshtastic.py}
IFS= read -r CANALE || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

[ -f "$PROGRAMMA" ] || fine "la rete radio non è installata su questo server: premere \"Installa\"."
grep -q '"certificato-convertitore"' "$PROGRAMMA" \
  || fine "la rete radio installata non supporta ancora la conversione dei dati dei gateway: serve mesh2tak 1.23.0 o successiva." \
          "Aggiornarla dalla sua pagina (\"Aggiorna il server\") e premere di nuovo."
canali_scritti "${CANALE:-}" || fine "$PROGRAMMA_DIFETTO" \
  "Per un gruppo del portale che si chiama \"tak_Squadra\" il canale è \"Squadra\"."
CANALE=$(printf '%s, ' "${CANALI_LETTI[@]}"); CANALE=${CANALE%, }
if [ "${#CANALI_LETTI[@]}" -gt 1 ]; then
  DOVE="nei canali \"$(printf '%s' "$CANALE" | sed 's/, /", "/g')\""; SOLO="nei soli canali"
else
  DOVE="nel canale \"$CANALE\""; SOLO="nel solo canale"
fi
command -v openssl >/dev/null 2>&1 || fine "su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."
[ -s "$FILES/ca.pem" ] || fine "autorità del TAK Server non trovata: il TAK Server è installato?"

echo "== Certificato per convertire i dati dei gateway (programma \"$NOME\")"
if certificato_del_programma_presente "$NOME" && [ -f "$PROGRAMMI/$NOME" ]; then
  prima=$(head -n 1 "$PROGRAMMI/$NOME" 2>/dev/null)
  if [ -n "$prima" ] && [ "$prima" != "$CANALE" ] && [ ! -f "$PROGRAMMI/$NOME.tolto" ]; then
    echo "  il programma esiste già, in \"$(printf '%s' "$prima" | sed 's/, /", "/g')\": aggiornamento dei canali e nuova consegna del certificato alla rete radio"
  else
    echo "  il programma esiste già: ripristino dei canali e nuova consegna del certificato alla rete radio"
  fi
fi
crea_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"
echo "  registrazione nel TAK Server, $DOVE: scrive e legge..."
registra_il_programma "$NOME" "$CANALE" entrambi rete-radio || fine "$PROGRAMMA_DIFETTO" \
  "Premere di nuovo il pulsante: il certificato è già presente, viene ripetuta solo la registrazione."

echo "  consegna alla rete radio..."
tmp=$(mktemp -d) || fine "impossibile preparare i file per la rete radio."
trap 'rm -rf "$tmp"' EXIT
if ! VECCHIA="$PASS_CERT" openssl pkey -in "$FILES/$NOME.key" -passin env:VECCHIA -out "$tmp/$NOME.key" 2>/dev/null; then
  fine "impossibile rimuovere la password dalla chiave del programma."
fi
openssl x509 -in "$FILES/$NOME.pem" -out "$tmp/$NOME.pem" 2>/dev/null || fine "il certificato del programma non si legge."
cat "$FILES/ca.pem" > "$tmp/ca.pem"
[ -s "$FILES/root-ca.pem" ] && cat "$FILES/root-ca.pem" >> "$tmp/ca.pem"
chiave=$(openssl pkey -in "$tmp/$NOME.key" -pubout 2>/dev/null | openssl sha256 2>/dev/null)
certificato=$(openssl x509 -in "$tmp/$NOME.pem" -noout -pubkey 2>/dev/null | openssl sha256 2>/dev/null)
if [ -z "$chiave" ] || [ "$chiave" != "$certificato" ]; then
  fine "la chiave non corrisponde al certificato del programma: non lo do alla rete radio."
fi
printf 'Server: %s\nPort: 8089\n' "$NOME_SERVER" > "$tmp/README.txt"
python3 - "$tmp" "$NOME" <<'FINE_PY' || fine "impossibile preparare il pacchetto per la rete radio."
import os, sys, zipfile
cartella, nome = sys.argv[1:3]
with zipfile.ZipFile(os.path.join(cartella, "ascolto-integration.zip"), "w") as z:
    for f in (nome + ".pem", nome + ".key", "ca.pem", "README.txt"):
        z.write(os.path.join(cartella, f), f)
FINE_PY
# mesh2tak con questo comando installa anche le librerie del convertitore, che poi usa un servizio senza privilegi.
# Con la maschera stretta di questo file (077) nascevano leggibili solo da root, e il convertitore non partiva:
# "Permission denied", gateway "non risponde" (visto l'11/12/2026 sul laboratorio vero, mesh2tak 1.30.1). Quindi
# mesh2tak si lancia con la maschera normale: quello che e' riservato ha i permessi che gli da' lui, file per file.
# Dalla 1.30.2 mesh2tak la maschera se la mette da solo, e rimette a posto le librerie gia' installate cosi'.
if ! ( umask 022; exec python3 -I "$PROGRAMMA" certificato-convertitore --pacchetto "$tmp/ascolto-integration.zip" ) \
     > "$tmp/uscita.txt" 2>&1; then
  sed 's/^/  /' "$tmp/uscita.txt" | tail -n 12
  fine "la rete radio non ha preso il certificato. Le ultime righe sono qui sopra."
fi

echo
echo "== In breve"
echo "✔ La rete radio ha il certificato per convertire i dati dei gateway, valido fino al $(scadenza "$FILES/$NOME.pem")."
echo "✔ Nel TAK Server il programma \"$NOME\" scrive e legge $SOLO \"$(printf '%s' "$CANALE" | sed 's/, /", "/g')\". Non è amministratore."
echo "  Legge per portare alle radio quello che arriva dal TAK Server, e per non ripetere chi è già collegato via internet."
echo "== Come si usa"
echo "  Adesso, nella pagina della rete, si può approvare un gateway nuovo (i suoi dati li converte questo server),"
echo "  passare al server un gateway già presente (\"Gestisci il Raspberry\", \"Chi converte\"), o approvarne uno"
echo "  che \"chiede solo di essere ascoltato\"."
echo "  Le radio che sentono compaiono sulla mappa di chi, nel portale, è in un gruppo che porta a \"$(printf '%s' "$CANALE" | sed 's/, /", "/g')\","
echo "  e quello che quelle persone scrivono dal TAK Server arriva alle radio."
exit 0
