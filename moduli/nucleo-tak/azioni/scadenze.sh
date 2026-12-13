#!/usr/bin/env bash
# Scadenze delle autorita' di certificazione e dei certificati del TAK Server.
#
# Adattato da infra-TAK (https://github.com/takwerx/infra-TAK), file scripts/guarddog/tak-intca-watch.sh,
# versione 10.4.1-alpha. Copyright (C) 2026 Andreas Johansson (TAKWERX). Licenza AGPL-3.0-or-later.
# Modificato per takit-stack il 18/11/2026. Da li' viene la regola degli avvisi: il primo a 90 giorni dalla
# scadenza, poi a 75, 60 e 45, poi ogni giorno sotto i 30, ricordando in un file l'ultimo avviso dato. Qui sono
# diversi i certificati guardati (anche quello del server, dell'amministratore e dei moduli), i testi, e il
# modo di avvisare: non un'email spedita da questo file, ma il risultato del pulsante nella console.
#
# Lo lancia la console: da un pulsante, e da sola ogni notte (TAKIT_DI_NOTTE). Di notte scrive solo quando
# c'e' un avviso da dare: cosi' nella console compaiono solo le notti in cui c'e' qualcosa da sapere.
# Con il pulsante mostra sempre tutte le scadenze. Non cambia nulla, a parte il ricordo degli avvisi dati.
# Sopra i 30 giorni e' un avviso; da 30 giorni in giu' e' un errore, perche' resti in rosso nella console.
set -uo pipefail
: "${TAKIT_DATI:?questo file va lanciato dalla console}"
FILES="$TAKIT_DATI/nucleo-tak/pacchetto-aperto/tak/certs/files"
RICORDO="$TAKIT_DATI/nucleo-tak/scadenze"
DI_NOTTE=${TAKIT_DI_NOTTE:-}
ADESSO=${TAKIT_ADESSO:-$(date +%s)}                 # nelle prove si puo' spostare il giorno

righe=()            # tutte le scadenze, per il pulsante
avvisi=()           # quelle di cui avvisare questa notte
peggiore=999999

# file del certificato, nome da mostrare, che cosa succede quando scade
guarda() {
  local file=$1 nome=$2 conseguenza=$3 fine quando giorni ultimo=-1 avvisa=0 tappa ricordo
  [ -f "$file" ] || return 0
  fine=$(openssl x509 -enddate -noout -in "$file" 2>/dev/null | cut -d= -f2)
  quando=$(date -d "$fine" +%s 2>/dev/null) || quando=""
  if [ -z "$fine" ] || [ -z "$quando" ]; then
    righe+=("  ! $nome: impossibile leggere la scadenza dal file $(basename "$file")")
    return 0
  fi
  giorni=$(( (quando - ADESSO) / 86400 ))
  [ "$giorni" -lt "$peggiore" ] && peggiore=$giorni
  if [ "$giorni" -le 0 ]; then
    righe+=("  ERRORE $nome: SCADUTO il $(date -d "$fine" '+%d/%m/%Y'). $conseguenza")
  else
    righe+=("  $([ "$giorni" -le 30 ] && echo ERRORE || { [ "$giorni" -le 90 ] && echo '!' || echo '✔'; }) $nome: scade il $(date -d "$fine" '+%d/%m/%Y'), tra $giorni giorni")
  fi
  ricordo="$RICORDO/$(printf '%s' "$nome" | tr ' ' '_' | tr -cd 'A-Za-z0-9_')"
  if [ "$giorni" -gt 90 ]; then
    rm -f "$ricordo"
    return 0
  fi
  [ -f "$ricordo" ] && ultimo=$(cat "$ricordo" 2>/dev/null) && ultimo=${ultimo:--1}
  case "$ultimo" in ''|*[!0-9-]*) ultimo=-1 ;; esac
  if [ "$giorni" -le 30 ]; then
    # sotto i 30 giorni: ogni giorno, una volta
    [ "$ultimo" != "$giorni" ] && avvisa=1
  else
    for tappa in 90 75 60 45; do
      if [ "$giorni" -le "$tappa" ] && { [ "$ultimo" -gt "$tappa" ] || [ "$ultimo" -eq -1 ]; }; then
        avvisa=1
        break
      fi
    done
  fi
  [ "$avvisa" -eq 1 ] || return 0
  if [ -n "$DI_NOTTE" ]; then
    mkdir -p "$RICORDO" && echo "$giorni" > "$ricordo"
  fi
  if [ "$giorni" -le 0 ]; then
    avvisi+=("ERRORE: $nome e' SCADUTO il $(date -d "$fine" '+%d/%m/%Y'). $conseguenza")
  elif [ "$giorni" -le 30 ]; then
    avvisi+=("ERRORE: $nome scade tra $giorni giorni, il $(date -d "$fine" '+%d/%m/%Y'). $conseguenza")
  else
    avvisi+=("! $nome scade tra $giorni giorni, il $(date -d "$fine" '+%d/%m/%Y'). $conseguenza")
  fi
}

if [ ! -d "$FILES" ]; then
  [ -n "$DI_NOTTE" ] && exit 0
  echo "== In breve"
  echo "! Il TAK Server non e' ancora installato: nessun certificato da verificare."
  exit 0
fi

server="$FILES/takserver.${TAKIT_DOMINIO:-}.pem"
[ -f "$server" ] || server="$FILES/takserver.pem"
guarda "$FILES/root-ca.pem" "L'autorita' radice" \
  "Quando scade, tutti i certificati vanno rifatti e tutti i telefoni arruolati di nuovo."
guarda "$FILES/ca.pem" "L'autorita' intermedia" \
  "Quando scade, il TAK Server non firma piu' certificati e quelli gia' dati non valgono piu': va preparata prima una intermedia nuova."
guarda "$server" "Il certificato del server" \
  "Quando scade, telefoni e programmi non si collegano piu' al TAK Server: va rifatto prima."
guarda "$FILES/admin.pem" "Il certificato dell'amministratore" \
  "Alla scadenza, non si entra piu' nella pagina di amministrazione del TAK Server con quel file: va rigenerato e consegnato di nuovo."
guarda "$FILES/takit-servizi.pem" "Il certificato dei moduli" \
  "Alla scadenza, il portale non comunica piu' con il TAK Server: si rigenera automaticamente con \"Aggiorna l'installazione\" del TAK Server."

if [ -n "$DI_NOTTE" ]; then
  [ "${#avvisi[@]}" -eq 0 ] && exit 0
  echo "== Scadenze dei certificati del TAK Server"
  printf '%s\n' "${righe[@]}"
  echo
  echo "== In breve"
  printf '%s\n' "${avvisi[@]}"
  [ "$peggiore" -le 30 ] && exit 1
  exit 0
fi

echo "== Scadenze dei certificati del TAK Server"
if [ "${#righe[@]}" -eq 0 ]; then
  echo "  nessun certificato trovato in $FILES"
else
  printf '%s\n' "${righe[@]}"
fi
echo
echo "== In breve"
if [ "${#righe[@]}" -eq 0 ]; then
  echo "! Nessun certificato da verificare."
elif [ "$peggiore" -le 0 ]; then
  echo "ERRORE: c'e' almeno un certificato scaduto: l'elenco e' qui sopra."
  exit 1
elif [ "$peggiore" -le 30 ]; then
  echo "ERRORE: la scadenza piu' vicina e' tra $peggiore giorni: l'elenco e' qui sopra."
  exit 1
elif [ "$peggiore" -le 90 ]; then
  echo "! La scadenza piu' vicina e' tra $peggiore giorni: va preparato il rinnovo. L'elenco e' qui sopra."
else
  echo "✔ Nessuna scadenza nei prossimi 90 giorni. La piu' vicina e' tra $peggiore giorni."
fi
exit 0
