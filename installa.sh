#!/usr/bin/env bash
# Installa la console takit su un server nuovo. È l'unico comando da lanciare nel terminale:
# da qui in poi tutto il resto (ingresso, login, TAK Server, copie...) si installa dalla console, nel browser.
#
# Uso, da amministratore, con questo repository già in /opt/takit-stack:
#   sudo bash /opt/takit-stack/installa.sh
#
# Si può rilanciare senza danni: non tocca quello che c'è già (impianto, segreti, dati) e alla fine
# chiede di nuovo la password del secondo accesso.
#
# Scritto per Ubuntu 24.04.
#
# Senza domande (solo per la prova automatica di installazione da zero, mai su un server in uso):
#   TAKIT_SENZA_DOMANDE=1 TAKIT_DOMINIO=prova.test TAKIT_PROFILO=centrale TAKIT_CERTIFICATI=interni bash installa.sh
# Con TAKIT_RIPRISTINO=1 il server attende il ripristino di un backup e non installa nessun modulo.
# Non chiede niente, non apre il secondo accesso (la prova non usa la pagina) e, con TAKIT_CERTIFICATI=interni,
# l'ingresso si firma i certificati da solo: quel nome non esiste su internet.
set -euo pipefail

QUI=$(cd "$(dirname "$0")" && pwd)
ETC=/etc/takit-stack
VAR=/var/lib/takit-stack
IMPIANTO=$ETC/impianto.json
DA_FINIRE=$ETC/installazione-da-finire    # c'e' finche' un server nuovo non ha avviato la prima installazione
UTENTE=takit-console

dici()   { printf '%s\n' "$*"; }
fatto()  { printf '  ✔ %s\n' "$*"; }
errore() { printf 'ERRORE: %s\n' "$*" >&2; exit 1; }

umask 022    # i permessi li decide ogni comando: non devono dipendere da come e' impostato il terminale
[ "$(id -u)" -eq 0 ] || errore "va eseguito come amministratore: sudo bash $0"
SENZA_DOMANDE=${TAKIT_SENZA_DOMANDE:-}
RIPRISTINO=""            # diventa 1 se sul server nuovo va ripristinato un backup
NUOVO=""                 # diventa 1 se questo comando scrive il file dell'impianto: il server e' nuovo
[ -t 0 ] || [ -n "$SENZA_DOMANDE" ] || errore "va eseguito da un terminale: pone alcune domande e richiede le password"
[ -f "$QUI/console/takit_console.py" ] || errore "console non trovata accanto a questo file"

dici "== Programmi necessari"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# Docker si installa solo se manca: su una macchina che ne ha gia' uno completo (un altro pacchetto, un'altra
# provenienza) quello di Ubuntu si scontrerebbe con il suo.
if docker compose version >/dev/null 2>&1 && docker buildx version >/dev/null 2>&1; then
  apt-get install -y -qq python3 git gnupg openssl ca-certificates >/dev/null
else
  apt-get install -y -qq python3 git gnupg openssl ca-certificates docker.io docker-compose-v2 docker-buildx >/dev/null
fi
systemctl enable --now docker >/dev/null 2>&1 || true
docker compose version >/dev/null 2>&1 || errore "Docker Compose non risponde dopo l'installazione"
docker buildx version >/dev/null 2>&1 || errore "il costruttore di immagini (docker-buildx) non risponde dopo l'installazione"
fatto "Python, Docker, gpg e openssl presenti"

dici "== Utente e cartelle"
id "$UTENTE" >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin "$UTENTE"
install -d -m 0750 -o root -g "$UTENTE" "$ETC"
install -d -m 0755 -o root -g root "$VAR" "$VAR/console" "$VAR/console/pubblico" "$VAR/console/pubblico/esiti"
install -d -m 0750 -o root -g root "$VAR/dati" "$VAR/copie"
# qui scrive solo il servizio web, che non ha privilegi: ci lascia le richieste, e basta
install -d -m 0750 -o "$UTENTE" -g "$UTENTE" "$VAR/console/servizio" "$VAR/console/servizio/lavori" "$VAR/console/servizio/tmp"
fatto "utente $UTENTE e cartelle pronti"

dici "== Il file dell'impianto"
if [ -f "$IMPIANTO" ]; then
  fatto "già presente, non modificato: $IMPIANTO"
  # (2.10.0) questo comando era stato interrotto prima di avviare la prima installazione: si riprende da li'
  if [ -f "$DA_FINIRE" ]; then
    dici "  ! l'installazione precedente è stata interrotta: riprende da qui"
    RIPRISTINO=$(cat "$DA_FINIRE")
    NUOVO=1
  fi
else
  dominio=""
  profilo=""
  certificati=""
  if [ -n "$SENZA_DOMANDE" ]; then
    dominio=${TAKIT_DOMINIO:-}
    profilo=${TAKIT_PROFILO:-centrale}
    printf '%s' "$dominio" | grep -Eq '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$' \
      || errore "senza domande serve TAKIT_DOMINIO, nel formato di un dominio (per esempio prova.test)"
    [ -f "$QUI/profili/$profilo.json" ] || errore "il profilo $profilo non esiste"
    case "${TAKIT_RIPRISTINO:-}" in
      ""|0) ;;
      1) RIPRISTINO=1 ;;
      *) errore "TAKIT_RIPRISTINO deve valere 1, oppure non esserci" ;;
    esac
    case "${TAKIT_CERTIFICATI:-pubblici}" in
      pubblici) ;;
      interni) certificati='  "certificati": "interni",' ;;
      *) errore "TAKIT_CERTIFICATI deve valere pubblici o interni" ;;
    esac
  fi
  chiedi_dominio() {
    dominio=""
    until printf '%s' "$dominio" | grep -Eq '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'; do
      read -r -p "  Dominio di questo server (per esempio tak.example.org): " dominio
    done
  }
  if [ -z "$SENZA_DOMANDE" ]; then
    chiedi_dominio
    # (2.10.0) I nomi si controllano qui: se non portano a questo server l'ingresso non ottiene i certificati, e il
    # problema si vedrebbe solo piu' tardi, a installazione avviata.
    until python3 "$QUI/strumenti/collegamento.py" nomi --dominio "$dominio"; do
      read -r -p "  Invio per ricontrollare, \"cambia\" per un altro dominio, \"salta\" per proseguire comunque: " risposta
      case "$risposta" in
        salta) dici "  ! nomi non verificati: senza, i certificati non arrivano e le pagine non si aprono"; break ;;
        cambia) chiedi_dominio ;;
      esac
    done
    dici "== Porte"
    dici "  Se il fornitore del server ha un firewall (per esempio Hetzner), aprire in ingresso, protocollo TCP:"
    dici "      80, 443, 8089, 8443, 8446   da qualunque indirizzo"
    dici "      19392 e 22                  preferibilmente solo dal proprio indirizzo"
    dici "  Da qui non si possono verificare: la prova è un telefono che si collega, uno degli ultimi passi della guida."
    read -r -p "  Invio quando sono aperte: " risposta
  fi
  until [ -f "$QUI/profili/$profilo.json" ]; do
    read -r -p "  Profilo (centrale o campo) [centrale]: " profilo
    profilo=${profilo:-centrale}
  done
  # (2.9.1) Da rispondere prima di installare qualunque modulo: il login appena installato ha segreti nuovi, e un
  # backup con segreti diversi non si puo' piu' ripristinare.
  if [ -z "$SENZA_DOMANDE" ]; then
    risposta=""
    until [ -n "$risposta" ]; do
      read -r -p "  Ripristinare su questo server un backup di un server precedente? (sì o no) [no]: " risposta
      case "${risposta:-no}" in
        s|S|si|SI|Si|sì|Sì|SÌ) risposta=si; RIPRISTINO=1 ;;
        n|N|no|NO|No) risposta=no ;;
        *) dici "  ! rispondere sì oppure no"; risposta="" ;;
      esac
    done
  fi
  NUOVO=1
  cat > "$IMPIANTO" <<JSON
{
  "formato": 1,
  "profilo": "$profilo",
  "dominio": "$dominio",
$certificati
  "estensioni": [],
  "radice": "$QUI",
  "lavoro": "$VAR/console",
  "segreti": "$ETC/segreti.env",
  "dati": "$VAR/dati",
  "motore": "$ETC/motore",
  "accesso": "$ETC/accesso",
  "copie": {"cartella": "$VAR/copie"}
}
JSON
  chown root:"$UTENTE" "$IMPIANTO"
  chmod 0640 "$IMPIANTO"
  printf '%s' "$RIPRISTINO" > "$DA_FINIRE"
  fatto "scritto $IMPIANTO"
fi
[ -f "$ETC/segreti.env" ] || install -m 0600 -o root -g root /dev/null "$ETC/segreti.env"

dici "== Servizi di sistema"
# Solo i servizi di sistema: il file dell'ingresso e quello del login li scrive la console quando installa
# un modulo, e rilanciando questo comando su un server già in uso non vanno toccati.
python3 "$QUI/strumenti/motore.py" sistema --impianto "$IMPIANTO" >/dev/null \
  || errore "il motore non riesce a scrivere i servizi: verificare le schede con  python3 $QUI/strumenti/controlla.py"
install -m 0644 "$ETC"/motore/systemd/takit-*.service "$ETC"/motore/systemd/takit-*.timer \
  "$ETC"/motore/systemd/takit-*.path /etc/systemd/system/
systemctl daemon-reload
python3 "$QUI/console/takit_console.py" lavora --impianto "$IMPIANTO"
# quali tenere accesi lo dice il motore, in un elenco: lo stesso che usa aggiorna.sh
# shellcheck disable=SC2046
systemctl enable --now $(cat "$ETC/motore/systemd/da-accendere.txt") >/dev/null
fatto "console, sorveglianza, backup e operazioni notturne installati"

# (4/12/2026) Su un server nuovo i moduli necessari si installano da soli, uno alla volta: ingresso, login, e dopo il
# TAK Server (che aspetta il suo pacchetto e le risposte di chi amministra) il portale. Gli aggiuntivi restano una
# scelta di chi amministra. Rilanciando questo comando su un server gia' in uso non parte niente.
# (4/12/2026: "il terminale deve chiedere la password da dare ad akadmin") Prima che parta, qui si sceglie la
# password del primo amministratore del login: scritta due volte, non si vede, e sul server ne resta solo l'impronta.
# La riceve akadmin quando il login si installa. Se non viene scelta l'installazione va avanti lo stesso: akadmin
# resta con una password provvisoria che nessuno conosce, e il Riepilogo della console dice come sceglierla dopo.
# (2.9.1) Se invece va ripristinato un backup non parte niente e la password di akadmin non si chiede: utenti e
# password tornano dal backup, e i moduli li installa il ripristino.
if [ -n "$NUOVO" ] && [ -n "$RIPRISTINO" ]; then
  dici "== Ripristino di un backup"
  python3 "$QUI/console/takit_console.py" prima-installazione --ripristino --impianto "$IMPIANTO"
elif [ -n "$NUOVO" ]; then
  if [ -z "$SENZA_DOMANDE" ]; then
    python3 "$QUI/console/takit_console.py" scegli-password --impianto "$IMPIANTO" \
      || dici "  ! password di akadmin non impostata: si può impostare in seguito, il Riepilogo della console indica come"
  elif [ -n "${TAKIT_PASSWORD_AKADMIN_FILE:-}" ]; then
    python3 "$QUI/console/takit_console.py" scegli-password --impianto "$IMPIANTO" --da-file "$TAKIT_PASSWORD_AKADMIN_FILE"
  fi
  dici "== Prima installazione"
  python3 "$QUI/console/takit_console.py" prima-installazione --impianto "$IMPIANTO" || true
fi
rm -f "$DA_FINIRE"

# Un server nuovo ha subito la sua memoria di scambio (decisione del 18/11/2026). Se non riesce non e' un motivo
# per fermare l'installazione: resta il pulsante "Crea la memoria di scambio" nella pagina della console.
if bash "$QUI/moduli/sistema/azioni/memoria-di-scambio.sh" >/dev/null 2>&1; then
  fatto "memoria di scambio attiva"
else
  dici "  ! memoria di scambio non creata: si può creare in seguito, dalla console (pagina \"Sistema\")"
fi

# Come e' collegata questa macchina a internet: si dice subito, perche' decide che cosa fare dopo. Guarda soltanto
# (strumenti/collegamento.py); se non riesce a guardare, l'installazione va avanti lo stesso.
dici ""
python3 "$QUI/strumenti/collegamento.py" guarda --impianto "$IMPIANTO" 2>/dev/null | sed 's/^/  /' || true

if [ -n "$SENZA_DOMANDE" ]; then
  dici ""
  dici "== In breve"
  dici "✔ Console installata, senza domande: l'accesso diretto non è attivo (installazione di prova automatica)."
  exit 0
fi

# La password del secondo accesso la sceglie chi installa, qui, scrivendola due volte.
python3 "$QUI/console/takit_console.py" apri-accesso --impianto "$IMPIANTO"
chgrp -R "$UTENTE" "$ETC/accesso"
chmod 0750 "$ETC/accesso"
systemctl restart takit-console.service
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow 19392/tcp >/dev/null && fatto "porta 19392 aperta nel firewall del server"
fi

indirizzo=$(hostname -I 2>/dev/null | awk '{print $1}')
dici ""
dici "== In breve"
dici "✔ Console installata. Aprirla nel browser: https://${indirizzo:-INDIRIZZO-DEL-SERVER}:19392/"
dici "! L'avviso del browser sul certificato è previsto. Accedere con la password appena impostata."
dici "! Con il firewall di Hetzner, aprire lì la porta 19392 (preferibilmente solo per il proprio indirizzo)."
if [ -n "$RIPRISTINO" ]; then
  dici "  Nessun modulo è stato installato: il Riepilogo contiene i passi per ripristinare il backup. Servono il backup"
  dici "  (o i dati dell'archivio esterno), la chiave dei backup e lo stesso pacchetto del TAK Server di prima."
  dici "  Al termine si accede con gli utenti e le password del backup; poi disattivare l'accesso diretto dal Riepilogo."
elif [ -n "$NUOVO" ]; then
  dici "  Ingresso e Login si stanno già installando automaticamente. Il Riepilogo contiene la guida, che richiede"
  dici "  il pacchetto del TAK Server e i dati dei certificati; poi accompagna passo per passo fino al collaudo."
  dici "  Nel login e nella console si accede come akadmin, con la password impostata qui sopra."
  dici "  Quando il login funziona, disattivare l'accesso diretto dal Riepilogo."
else
  dici "  Quando il login funziona, disattivare l'accesso diretto dal Riepilogo."
fi
