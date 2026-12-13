#!/usr/bin/env bash
# Prepara il "relay": una macchina piccola con un indirizzo pubblico fisso, che gira alla macchina dello stack tutto
# quello che arriva sulle sue porte, attraverso un tunnel cifrato (WireGuard) che la macchina dello stack apre da se'.
#
#   telefono --> indirizzo pubblico del relay :443 :8089 ... --inoltro del nucleo di Linux--> tunnel --> stack
#
# L'inoltro e' fatto dal nucleo (DNAT): sul relay non c'e' nessun programma in mezzo, e il traffico cifrato del TAK
# Server passa intatto. Il relay non puo' leggere niente.
#
# Questo file NON si lancia a mano e non si scarica da internet: lo manda lo stack al relay attraverso SSH
# (strumenti/collegamento.py), quindi e' sempre quello della versione installata.
#
# Adattato da infra-TAK (https://github.com/takwerx/infra-TAK), versione 10.4.8-alpha, file
# scripts/connectivity-anchor-bootstrap.sh, Copyright (C) 2026 Andreas Johansson, TAKWERX. Licenza AGPL-3.0-or-later,
# la stessa di takit-stack. Modificato per takit-stack il 2/12/2026. Presi da li': lo schema (tunnel a due capi con
# indirizzi fissi, inoltro DNAT, ritorno mascherato), le due porte UDP 51820 e 443, MTU 1280, le regole inserite in
# testa per le immagini che finiscono con un rifiuto, la protezione che non gira nel tunnel la porta del tunnel.
# Cambiato: le porte da girare le dice lo stack (le dichiarano le schede dei moduli), le regole stanno in catene
# proprie che si riscrivono per intero a ogni passaggio (una porta tolta sparisce), niente programma di prova sul
# relay, funziona anche dove non c'e' systemd.
#
# Uso (sul relay, da amministratore):
#   RELAY_PORTA=51820 RELAY_TCP="80 443 8089 8443 8446" bash relay.sh prepara
#   bash relay.sh macchina <chiave pubblica WireGuard della macchina dello stack>
#   bash relay.sh stato
set -euo pipefail

SCHEDA=takitrelay                 # il nome del tunnel, uguale ai due capi
PORTA=${RELAY_PORTA:-51820}       # 51820: la piu' sicura sulle reti cellulari; 443: per i Wi-Fi che lasciano solo quella
TCP=${RELAY_TCP:-80 443 8089 8443 8446}
UDP=${RELAY_UDP:-}
RETE_QUI=172.31.99.1              # fuori apposta dallo spazio 100.64/10 delle reti degli operatori
RETE_MACCHINA=172.31.99.2
CARTELLA=/etc/wireguard
CATENA=TAKIT_RELAY

errore() { echo "ERRORE: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || errore "serve l'amministratore"
case "$PORTA" in 443) ALTRA=51820 ;; 51820) ALTRA=443 ;; *) errore "la porta del tunnel puo' essere 51820 o 443" ;; esac
for p in $TCP $UDP; do
  case "$p" in ''|*[!0-9]*) errore "porta non valida: $p" ;; esac
  [ "$p" -ge 1 ] && [ "$p" -le 65535 ] || errore "porta non valida: $p"
  [ "$p" -ne 22 ] || errore "la porta 22 e' quella di accesso al relay: non viene inoltrata"
done

con_systemd() { command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; }

installa() {
  command -v wg >/dev/null 2>&1 && command -v iptables >/dev/null 2>&1 && return 0
  if command -v apt-get >/dev/null 2>&1; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq >/dev/null 2>&1 || true
    apt-get install -y -qq wireguard-tools iptables iproute2 >/dev/null
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y -q wireguard-tools iptables iproute >/dev/null
  else
    errore "impossibile installare WireGuard su questo relay: serve Ubuntu, Debian o una distribuzione con dnf"
  fi
}

# Una regola che c'e' gia' non si aggiunge due volte.
in_testa() { local tabella=$1; shift; iptables -t "$tabella" -C "$@" 2>/dev/null || iptables -t "$tabella" -I "$@"; }

regole() {
  local tabella p
  for tabella in nat filter; do
    iptables -t "$tabella" -N "$CATENA" 2>/dev/null || true
    iptables -t "$tabella" -F "$CATENA"
  done
  in_testa nat PREROUTING -j "$CATENA"
  in_testa filter FORWARD -j "$CATENA"
  for p in $TCP; do
    iptables -t nat -A "$CATENA" ! -i "$SCHEDA" -p tcp --dport "$p" -j DNAT --to-destination "$RETE_MACCHINA:$p"
    iptables -t filter -A "$CATENA" -d "$RETE_MACCHINA" -p tcp --dport "$p" -j ACCEPT
  done
  for p in $UDP; do
    # girare nel tunnel la porta su cui il tunnel arriva lo strozzerebbe
    if [ "$p" = "$PORTA" ] || [ "$p" = "$ALTRA" ]; then continue; fi
    iptables -t nat -A "$CATENA" ! -i "$SCHEDA" -p udp --dport "$p" -j DNAT --to-destination "$RETE_MACCHINA:$p"
    iptables -t filter -A "$CATENA" -d "$RETE_MACCHINA" -p udp --dport "$p" -j ACCEPT
  done
  iptables -t filter -A "$CATENA" -s "$RETE_MACCHINA" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  # il tunnel risponde su tutte e due le porte: la macchina puo' usare l'una o l'altra senza rifare niente
  iptables -t nat -A "$CATENA" ! -i "$SCHEDA" -p udp --dport "$ALTRA" -j REDIRECT --to-ports "$PORTA"
  in_testa nat POSTROUTING -o "$SCHEDA" -d "$RETE_MACCHINA" -j MASQUERADE
  in_testa filter INPUT -p udp --dport "$PORTA" -j ACCEPT
  in_testa filter INPUT -p udp --dport "$ALTRA" -j ACCEPT
  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q 'Status: active'; then
    ufw allow "$PORTA/udp" >/dev/null; ufw allow "$ALTRA/udp" >/dev/null
    for p in $TCP; do ufw allow "$p/tcp" >/dev/null; done
    for p in $UDP; do [ "$p" = "$PORTA" ] || [ "$p" = "$ALTRA" ] || ufw allow "$p/udp" >/dev/null; done
  fi
  # le regole devono restare dopo un riavvio del relay
  if ! command -v netfilter-persistent >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1 && con_systemd; then
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq iptables-persistent >/dev/null 2>&1 || true
  fi
  if command -v netfilter-persistent >/dev/null 2>&1; then netfilter-persistent save >/dev/null 2>&1 || true; fi
}

accendi() {
  con_systemd && { systemctl enable "wg-quick@$SCHEDA" >/dev/null 2>&1 || true; }
  if ip link show "$SCHEDA" >/dev/null 2>&1; then
    # Il tunnel c'e' gia': gli si danno le impostazioni nuove senza spegnerlo. Spento e riacceso, il relay non
    # saprebbe piu' dove sta la macchina finche' non e' lei a farsi sentire (fino a 25 secondi), e intanto da fuori
    # non passerebbe niente: visto nel laboratorio automatico il 2/12/2026.
    wg syncconf "$SCHEDA" <(wg-quick strip "$SCHEDA")
  elif con_systemd; then
    systemctl restart "wg-quick@$SCHEDA"
  else
    wg-quick up "$SCHEDA" >/dev/null 2>&1 || errore "il tunnel non si accende"
  fi
}

scrivi_il_tunnel() {   # $1: la chiave pubblica della macchina, oppure niente
  local nuovo="$CARTELLA/$SCHEDA.conf.nuovo"
  ( umask 077
    { echo "[Interface]"
      echo "Address = $RETE_QUI/24"
      echo "ListenPort = $PORTA"
      echo "MTU = 1280"            # sulle reti cellulari i pacchetti piu' grandi si perdono senza dirlo
      echo "PrivateKey = $(cat "$CARTELLA/$SCHEDA.chiave")"
      if [ -n "${1:-}" ]; then
        echo; echo "[Peer]"; echo "PublicKey = $1"; echo "AllowedIPs = $RETE_MACCHINA/32"
      fi
    } > "$nuovo" )
  mv "$nuovo" "$CARTELLA/$SCHEDA.conf"
}

macchina_di_adesso() { sed -n 's/^PublicKey = //p' "$CARTELLA/$SCHEDA.conf" 2>/dev/null | head -n 1; }

cmd_prepara() {
  installa
  echo 'net.ipv4.ip_forward=1' > /etc/sysctl.d/99-takit-relay.conf 2>/dev/null || true
  sysctl -q -w net.ipv4.ip_forward=1 2>/dev/null || [ "$(cat /proc/sys/net/ipv4/ip_forward)" = 1 ] \
    || errore "impossibile attivare l'inoltro dei pacchetti su questo relay"
  mkdir -p "$CARTELLA"; chmod 700 "$CARTELLA"
  if [ ! -s "$CARTELLA/$SCHEDA.chiave" ]; then
    ( umask 077; wg genkey > "$CARTELLA/$SCHEDA.chiave" )
  fi
  scrivi_il_tunnel "$(macchina_di_adesso)"
  accendi
  regole
  echo "CHIAVE_DEL_RELAY=$(wg pubkey < "$CARTELLA/$SCHEDA.chiave")"
  echo "PORTE_GIRATE=tcp:${TCP// /,} udp:${UDP// /,}"
}

cmd_macchina() {
  local chiave=${1:-}
  printf '%s' "$chiave" | grep -Eq '^[A-Za-z0-9+/]{43}=$' || errore "quella non e' una chiave pubblica di WireGuard"
  [ -s "$CARTELLA/$SCHEDA.chiave" ] || errore "il relay non e' ancora preparato"
  scrivi_il_tunnel "$chiave"       # una macchina sola per relay: quella di prima, se c'era, non entra piu'
  accendi
  echo "MACCHINA_AUTORIZZATA=$chiave"
}

cmd_stato() {
  wg show "$SCHEDA" 2>/dev/null || echo "tunnel spento"
  echo "regole di inoltro:"
  iptables -t nat -S "$CATENA" 2>/dev/null | grep -c DNAT || true
}

case "${1:-}" in
  prepara)  cmd_prepara ;;
  macchina) cmd_macchina "${2:-}" ;;
  stato)    cmd_stato ;;
  *)        errore "uso: relay.sh prepara | macchina <chiave pubblica> | stato" ;;
esac
