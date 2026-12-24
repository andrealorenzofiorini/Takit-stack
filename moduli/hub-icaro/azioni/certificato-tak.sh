#!/usr/bin/env bash
# Pulsante "Certificato TAK dell'Hub" (13/12/2026: "facciamo B"). Dalla 0.3.1 ICARO Web dal computer non manda
# la posizione e vede i dati TAK attraverso il certificato dell'Hub ("EUD di emergenza" a parte): il gestore lo chiama
# "solo ascolto col certificato dell'Hub". Senza certificato l'Hub non e' collegato, e ICARO Web non mostra i dati TAK.
# Legge soltanto. Dalle 18:45 (2.5.7) alle 23:51 (2.5.9) del 13/12 scriveva anche, su richiesta; poi, sempre su richiesta: "Sì e
# pubblica", sola lettura. Motivi: le regole del 15/11 (ogni utente di ICARO arriva al TAK Server con il suo
# certificato, niente certificato condiviso per i dati degli utenti; le app di ICARO sono gia' EUD); scrivendo, l'Hub
# rimanderebbe con un'unica identita' le posizioni di tutti gli utenti di ICARO, di ogni agenzia, nel canale scelto e
# non in quelli della persona (doppioni sulla mappa, gruppi di TAK Portal scavalcati) e i disegni di chiunque usi
# ICARO Web. Per mandare dati da ICARO Web c'e' "EUD di emergenza", con il certificato personale.
# Riceve una riga: il canale, o piu' canali separati da una virgola (nella console si scelgono da un elenco; ripremendo
# si cambiano).
#
# Che cosa fa, nell'ordine:
#   1. crea e registra nel TAK Server il programma "hub-icaro", che legge soltanto nei canali scelti e non e' mai
#      amministratore, come "Crea il certificato per un programma" (moduli/nucleo-tak/servizi/programmi.sh: script
#      ufficiale del pacchetto, comando della guida). Quello che l'Hub prova a mandare (nel codice letto il 7/12: i
#      disegni di ICARO e le posizioni dei suoi utenti) il TAK Server non lo inoltra; ripremendo, un Hub registrato
#      nei due sensi con la 2.5.7 o la 2.5.8 torna alla sola lettura;
#   2. mette nella cartella dei certificati dell'Hub ($TAKIT_DATI/hub-icaro/tak, che il programma dell'Hub vede in sola
#      lettura) client.pem, client.key (senza password: ICARO la legge cosi') e ca.pem (le autorita' con cui
#      riconoscere il TAK Server). Li legge solo l'utente dei contenitori di ICARO;
#   3. riavvia il programma dell'Hub (pochi secondi) e verifica che si colleghi al TAK Server
#      (takserver.<dominio>:8089: dentro lo stack porta direttamente al TAK Server).
# Quello che l'Hub riceve e' visibile a chiunque acceda a ICARO Web, di qualunque agenzia, finche' ICARO non mostra a
# ogni utente solo i canali dei suoi gruppi: la conferma del pulsante lo dice. Per togliere l'accesso:
# "Revoca l'accesso a un programma" nella pagina del TAK Server; disinstallando l'Hub si toglie da solo.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
NUCLEO="$QUI/../../nucleo-tak/servizi"          # chi offre l'interfaccia tak-dati: il TAK Server
source "$NUCLEO/comune.sh"
source "$NUCLEO/per-i-servizi.sh"
source "$NUCLEO/programmi.sh"
umask 077

NOME=hub-icaro
HUB="$TAKIT_DATI/hub-icaro"
CERTIFICATI="$HUB/tak"
API=takit-hub-icaro-api-1
PORTA=${TAKIT_PORTA_HUB_ICARO:-19540}
UTENTE_HUB=1000                                   # l'utente dei contenitori di ICARO
ATTESA_AVVIO=${TAKIT_PROVA_ATTESA_AVVIO:-180}     # secondi: il programma dell'Hub riparte
ATTESA_TAK=${TAKIT_PROVA_ATTESA_TAK:-90}          # secondi: l'Hub riprova a cercare il certificato ogni 30
PAUSA=${TAKIT_PROVA_PAUSA:-3}
IFS= read -r CANALE || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

[ -s "$HUB/versione-in-uso" ] || fine "l'Hub di ICARO non è installato su questo server: prima premere \"Installa\"."
canali_scritti "${CANALE:-}" || fine "$PROGRAMMA_DIFETTO" \
  "Per un gruppo del portale che si chiama \"tak_Squadra\" il canale è \"Squadra\"."
CANALE=$(printf '%s, ' "${CANALI_LETTI[@]}"); CANALE=${CANALE%, }
ELENCO="\"$(printf '%s' "$CANALE" | sed 's/, /", "/g')\""
if [ "${#CANALI_LETTI[@]}" -gt 1 ]; then DOVE="nei canali $ELENCO"; else DOVE="nel canale $ELENCO"; fi
command -v openssl >/dev/null 2>&1 || fine "su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."
[ -s "$FILES/ca.pem" ] || fine "autorità del TAK Server non trovata: il TAK Server è installato?"

echo "== Certificato TAK dell'Hub di ICARO (programma \"$NOME\")"
if certificato_del_programma_presente "$NOME" && [ -f "$PROGRAMMI/$NOME" ]; then
  prima=$(head -n 1 "$PROGRAMMI/$NOME" 2>/dev/null)
  if [ -n "$prima" ] && [ "$prima" != "$CANALE" ] && [ ! -f "$PROGRAMMI/$NOME.tolto" ]; then
    echo "  il programma esiste già, in \"$(printf '%s' "$prima" | sed 's/, /", "/g')\": aggiornamento dei canali"
  else
    echo "  il programma esiste già: ripristino dei canali e nuova consegna del certificato all'Hub"
  fi
fi
crea_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"
echo "  registrazione nel TAK Server, $DOVE: legge soltanto..."
registra_il_programma "$NOME" "$CANALE" legge hub-icaro || fine "$PROGRAMMA_DIFETTO" \
  "Premere di nuovo il pulsante: il certificato è già presente, viene ripetuta solo la registrazione."

echo "  consegna all'Hub..."
mkdir -p "$CERTIFICATI" && chmod 700 "$CERTIFICATI" || fine "impossibile creare la cartella dei certificati dell'Hub."
tmp="$HUB/.tak.nuovo"
rm -rf "$tmp"; mkdir -m 700 "$tmp" || fine "impossibile preparare i file per l'Hub."
if ! VECCHIA="$PASS_CERT" openssl pkey -in "$FILES/$NOME.key" -passin env:VECCHIA -out "$tmp/client.key" 2>/dev/null; then
  rm -rf "$tmp"; fine "impossibile rimuovere la password dalla chiave del programma."
fi
openssl x509 -in "$FILES/$NOME.pem" -out "$tmp/client.pem" 2>/dev/null || { rm -rf "$tmp"; fine "il certificato del programma non si legge."; }
# le autorita' per riconoscere il TAK Server: quella che firma e la radice (ICARO non accetta una catena a meta')
cat "$FILES/ca.pem" > "$tmp/ca.pem"
[ -s "$FILES/root-ca.pem" ] && cat "$FILES/root-ca.pem" >> "$tmp/ca.pem"
chiave=$(openssl pkey -in "$tmp/client.key" -pubout 2>/dev/null | openssl sha256 2>/dev/null)
certificato=$(openssl x509 -in "$tmp/client.pem" -noout -pubkey 2>/dev/null | openssl sha256 2>/dev/null)
if [ -z "$chiave" ] || [ "$chiave" != "$certificato" ]; then
  rm -rf "$tmp"; fine "la chiave non corrisponde al certificato del programma: non viene consegnata all'Hub."
fi
chmod 400 "$tmp/client.key"; chmod 444 "$tmp/client.pem" "$tmp/ca.pem"
if [ "$(id -u)" -eq 0 ]; then
  chown "$UTENTE_HUB:$UTENTE_HUB" "$tmp/client.key" "$tmp/client.pem" "$tmp/ca.pem" "$CERTIFICATI" \
    || { rm -rf "$tmp"; fine "impossibile assegnare i file all'utente dei contenitori di ICARO."; }
fi
mv -f "$tmp/client.pem" "$CERTIFICATI/client.pem" && mv -f "$tmp/client.key" "$CERTIFICATI/client.key" \
  && mv -f "$tmp/ca.pem" "$CERTIFICATI/ca.pem" || { rm -rf "$tmp"; fine "impossibile copiare i file nella cartella dell'Hub."; }
rm -rf "$tmp"

# L'Hub dice come va il suo collegamento con il TAK Server (/api/tak/status, senza login): COLLEGATO, SENZA (non trova
# il certificato), ATTESA <ultimo errore> (lo ha, non e' ancora collegato) o SPENTO (non risponde)
stato_tak() {
  PORTA="$PORTA" python3 -I - <<'PY' 2>/dev/null || echo "SPENTO"
import json, os, re, urllib.request
with urllib.request.urlopen(f"http://127.0.0.1:{os.environ['PORTA']}/api/tak/status", timeout=10) as r:
    d = json.loads(r.read(200000).decode())
i = d.get("ingress") if isinstance(d, dict) and isinstance(d.get("ingress"), dict) else {}
e = re.sub(r"[^\w .:/()'-]", "", str(i.get("lastError") or ""))[:160]
print("COLLEGATO" if i.get("connected") is True else ("SENZA" if not i.get("certConfigured") else "ATTESA " + e))
PY
}

echo "  riavvio del programma dell'Hub, per leggere il certificato (pochi secondi)..."
"$D" restart "$API" >/dev/null 2>&1 || fine "impossibile riavviare il programma dell'Hub." \
  "Il certificato è nella cartella dell'Hub e registrato nel TAK Server: premere \"Riavvia\" in questa pagina."
inizio=$SECONDS
until [ "$(stato_tak)" != "SPENTO" ]; do
  [ $((SECONDS - inizio)) -lt "$ATTESA_AVVIO" ] || fine "l'Hub non risponde dopo il riavvio." \
    "Il certificato è al suo posto: quando l'Hub risponde, \"Controlla l'Hub di ICARO\" dice se è collegato al TAK Server."
  sleep "$PAUSA"
done
inizio=$SECONDS
while :; do
  stato=$(stato_tak)
  [ "$stato" = "COLLEGATO" ] && break
  if [ $((SECONDS - inizio)) -ge "$ATTESA_TAK" ]; then
    case "$stato" in
      SENZA) fine "l'Hub non trova il certificato." \
        "La sua installazione è precedente a questo pulsante: premere \"Aggiorna l'installazione\" in questa pagina, poi di nuovo questo pulsante." ;;
      ATTESA*) motivo=${stato#ATTESA }
        fine "l'Hub ha il certificato ma non si collega al TAK Server${motivo:+ ($motivo)}." \
          "Il certificato è registrato: \"Controlla l'Hub di ICARO\" dice se il collegamento arriva più tardi." ;;
      *) fine "l'Hub non risponde." ;;
    esac
  fi
  sleep "$PAUSA"
done

echo
echo "== In breve"
echo "✔ L'Hub di ICARO è collegato al TAK Server e ascolta $DOVE. Certificato valido fino al $(scadenza "$CERTIFICATI/client.pem")."
echo "✔ Nel TAK Server il programma \"$NOME\" legge soltanto (non scrive) e non è amministratore."
echo "! Quello che arriva in questi canali è visibile a chiunque acceda a ICARO Web, di qualunque agenzia."
echo "  Premendo di nuovo il pulsante si cambiano i canali; \"Revoca l'accesso a un programma\" (pagina del TAK Server) lo esclude."
exit 0
