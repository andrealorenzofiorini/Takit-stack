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
# NON ANCORA PROVATO SU UNA MACCHINA: è scritto per Ubuntu 24.04 e va lanciato la prima volta in laboratorio.
set -euo pipefail

QUI=$(cd "$(dirname "$0")" && pwd)
ETC=/etc/takit-stack
VAR=/var/lib/takit-stack
IMPIANTO=$ETC/impianto.json
UTENTE=takit-console

dici()   { printf '%s\n' "$*"; }
fatto()  { printf '  ✔ %s\n' "$*"; }
errore() { printf 'ERRORE: %s\n' "$*" >&2; exit 1; }

umask 022    # i permessi li decide ogni comando: non devono dipendere da come e' impostato il terminale
[ "$(id -u)" -eq 0 ] || errore "va lanciato come amministratore: sudo bash $0"
[ -t 0 ] || errore "va lanciato da un terminale: fa due domande e chiede di scegliere una password"
[ -f "$QUI/console/takit_console.py" ] || errore "non trovo la console accanto a questo file"

dici "== Programmi che servono"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 git gnupg openssl ca-certificates docker.io docker-compose-v2 docker-buildx >/dev/null
systemctl enable --now docker >/dev/null 2>&1 || true
docker compose version >/dev/null 2>&1 || errore "Docker Compose non risponde dopo l'installazione"
docker buildx version >/dev/null 2>&1 || errore "il costruttore di immagini (docker-buildx) non risponde dopo l'installazione"
fatto "Python, Docker, gpg e openssl ci sono"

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
  fatto "c'è già, non lo tocco: $IMPIANTO"
else
  dominio=""
  until printf '%s' "$dominio" | grep -Eq '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'; do
    read -r -p "  Dominio di questo server (per esempio lab.takit.org): " dominio
  done
  profilo=""
  until [ -f "$QUI/profili/$profilo.json" ]; do
    read -r -p "  Profilo (centrale o campo) [centrale]: " profilo
    profilo=${profilo:-centrale}
  done
  cat > "$IMPIANTO" <<JSON
{
  "formato": 1,
  "profilo": "$profilo",
  "dominio": "$dominio",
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
  fatto "scritto $IMPIANTO"
fi
[ -f "$ETC/segreti.env" ] || install -m 0600 -o root -g root /dev/null "$ETC/segreti.env"

dici "== Servizi di sistema"
# Solo i servizi di sistema: il file dell'ingresso e quello del login li scrive la console quando installa
# un modulo, e rilanciando questo comando su un server già in uso non vanno toccati.
python3 "$QUI/strumenti/motore.py" sistema --impianto "$IMPIANTO" >/dev/null \
  || errore "il motore non riesce a scrivere i servizi: controlla le schede con  python3 $QUI/strumenti/controlla.py"
install -m 0644 "$ETC"/motore/systemd/takit-*.service "$ETC"/motore/systemd/takit-*.timer \
  "$ETC"/motore/systemd/takit-*.path /etc/systemd/system/
systemctl daemon-reload
python3 "$QUI/console/takit_console.py" lavora --impianto "$IMPIANTO"
# quali tenere accesi lo dice il motore, in un elenco: lo stesso che usa aggiorna.sh
# shellcheck disable=SC2046
systemctl enable --now $(cat "$ETC/motore/systemd/da-accendere.txt") >/dev/null
fatto "console, sorveglianza, copie e giro di ogni notte installati"

# Un server nuovo ha subito la sua memoria di scambio (decisione del 18/11/2026). Se non riesce non e' un motivo
# per fermare l'installazione: resta il pulsante "Crea la memoria di scambio" nella pagina della console.
if bash "$QUI/moduli/sistema/azioni/memoria-di-scambio.sh" >/dev/null 2>&1; then
  fatto "memoria di scambio a posto"
else
  dici "  ! memoria di scambio non creata: si fa dopo, dalla console (pagina \"Console takit\")"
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
dici "✔ La console è installata. Aprila nel browser: https://${indirizzo:-INDIRIZZO-DEL-SERVER}:19392/"
dici "! Il browser avvisa del certificato: è previsto. Entra con la password che hai appena scelto."
dici "! Se usi il firewall di Hetzner, apri lì la porta 19392 (meglio se solo per il tuo indirizzo)."
dici "  Da lì: installa Ingresso, poi Login. Quando il login funziona, chiudi il secondo accesso dal Riepilogo."
