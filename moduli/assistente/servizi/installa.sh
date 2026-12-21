#!/usr/bin/env bash
# Installa, o reinstalla, il connettore per Claude. Lo lancia il motore, da amministratore del server, con le variabili
# TAKIT_... Il programma (assistente.py, accanto) resta nella cartella dello stack: qui si creano l'utente di sistema
# senza privilegi, le cartelle, il collegamento al login unico (login.py) e i servizi di systemd. Il motore poi li attiva
# (servizi.sistema della scheda) e l'ingresso pubblica il sottodominio del connettore.
set -uo pipefail
: "${TAKIT_IMPIANTO:?manca TAKIT_IMPIANTO: questo file lo lancia il motore}"
: "${TAKIT_RADICE:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_DATI:?}"
QUI="$(cd "$(dirname "$0")" && pwd)"
UTENTE=takit-assistente
PORTA=19580
STATO=/var/lib/takit-assistente
SYSTEMD="${TAKIT_PROVA_SYSTEMD:-/etc/systemd/system}"
BASE="https://${TAKIT_PAGINA:-mcp.$TAKIT_DOMINIO}"
BASE="${BASE%/}"
LAVORO="$(python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1] + "/strumenti"); import impianto; print(impianto.leggi_impianto(sys.argv[2]).lavoro)' "$TAKIT_RADICE" "$TAKIT_IMPIANTO")" || {
  echo "ERRORE: impossibile leggere il file dell'impianto."; exit 1; }

echo "== Utente di sistema"
if ! id "$UTENTE" >/dev/null 2>&1; then
  useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$UTENTE" || {
    echo "ERRORE: impossibile creare l'utente $UTENTE."; exit 1; }
  echo "  ✔ creato $UTENTE (senza privilegi, senza accesso al terminale)"
else
  echo "  ✔ $UTENTE già presente"
fi

echo "== Cartelle"
# <lavoro>/assistente e' dell'amministratore: il connettore vi scrive solo le richieste di pulsanti, e legge i codici
# del login e i file che la console gli consegna
install -d -m 0755 -o root -g root "$LAVORO/assistente" || exit 1
install -d -m 0700 -o "$UTENTE" -g "$UTENTE" "$LAVORO/assistente/richieste" || exit 1
install -d -m 0750 -o root -g "$UTENTE" "$LAVORO/assistente/consegne" || exit 1
echo "  ✔ $LAVORO/assistente"

echo "== Login unico"
python3 -I "$QUI/login.py" collega --impianto "$TAKIT_IMPIANTO" --base "$BASE" || exit 1

echo "== Servizi di sistema"
scrivi() {  # nome, contenuto: solo se cambia
  local file="$SYSTEMD/$1" nuovo
  nuovo="$(mktemp)"
  printf '%s\n' "$2" > "$nuovo"
  if ! cmp -s "$nuovo" "$file" 2>/dev/null; then
    install -m 0644 -o root -g root "$nuovo" "$file"
    echo "  ✔ $1"
  else
    echo "  ✔ $1 (invariato)"
  fi
  rm -f "$nuovo"
}
scrivi takit-assistente.service "# Scritto dal modulo Assistente di takit-stack. Non modificare a mano.
[Unit]
Description=takit: connettore per Claude (sola lettura, senza privilegi)
After=network.target

[Service]
User=$UTENTE
Group=$UTENTE
ExecStart=/usr/bin/python3 -I $QUI/assistente.py servi --lavoro $LAVORO --stato $STATO --radice $TAKIT_RADICE --base $BASE --dati $TAKIT_DATI --porta $PORTA
Restart=on-failure
RestartSec=5
StateDirectory=takit-assistente
StateDirectoryMode=0700
UMask=0077
Environment=TZ=Europe/Rome
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
SystemCallArchitectures=native
CapabilityBoundingSet=
AmbientCapabilities=
ReadWritePaths=$LAVORO/assistente/richieste
MemoryMax=256M
TasksMax=64

[Install]
WantedBy=multi-user.target"
scrivi takit-assistente-richieste.path "# Scritto dal modulo Assistente di takit-stack. Non modificare a mano.
[Unit]
Description=takit: il connettore per Claude chiede un pulsante

[Path]
PathExistsGlob=$LAVORO/assistente/richieste/*.json
Unit=takit-assistente-richieste.service

[Install]
WantedBy=multi-user.target"
scrivi takit-assistente-richieste.service "# Scritto dal modulo Assistente di takit-stack. Non modificare a mano.
[Unit]
Description=takit: la console ricontrolla ed esegue i pulsanti chiesti dal connettore per Claude

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $TAKIT_RADICE/console/takit_console.py assistente --impianto $TAKIT_IMPIANTO"
if [ -z "${TAKIT_PROVA_SYSTEMD:-}" ]; then
  systemctl daemon-reload
  # una reinstallazione (stack aggiornato) deve far ripartire il programma nuovo
  systemctl try-restart takit-assistente.service 2>/dev/null || true
fi
echo "  indirizzo del connettore: $BASE/mcp"
