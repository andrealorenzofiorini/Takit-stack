#!/usr/bin/env bash
# Crea il certificato con cui un programma (un sensore, un ponte verso un altro sistema, uno strumento di
# prova) si collega al TAK Server, e lo consegna in un file .p12 protetto da una password scelta adesso.
# Riceve quattro righe: il nome del programma, il canale, che cosa fa nel canale (scrive, legge, scrive e legge; dal
# 20/11/2026: per esempio l'Hub di ICARO in solo ascolto), la password del file.
#
# Che cosa fa, nell'ordine:
#   1. crea il certificato con lo script ufficiale del pacchetto (./makeCert.sh client <nome>), nel contenitore
#      ufficiale dei certificati, senza rete: lo firma l'autorita' intermedia di questo server;
#   2. lo registra nel TAK Server con il comando della guida (UserManager.jar certmod, -g per leggere e scrivere, -ig
#      per scrivere, -og per leggere; guida 18.3): il programma entra in quel solo canale. NON e' amministratore: non
#      vede la pagina di amministrazione e non gli altri canali;
#   3. prepara il file .p12 con dentro anche il certificato dell'autorita', e lo consegna una volta sola.
# Non cambia di chi il server si fida e non tocca i certificati che ci sono gia'. Se il programma esiste gia'
# (creato da questo pulsante) ne consegna una copia nuova e gli rimette il canale scritto adesso.
# Togliere l'accesso a un programma: azioni/togli-programma.sh. Revocare un certificato non e' ancora scritto.
# Crea e registra con servizi/programmi.sh, lo stesso che usa Node-RED (modulo flussi) per i suoi programmi.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_CONSEGNA:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
source "$QUI/../servizi/per-i-servizi.sh"          # da li' viene il comando che crea un certificato
source "$QUI/../servizi/programmi.sh"
umask 077

IFS= read -r NOME || true
IFS= read -r CANALE || true
IFS= read -r COSA || true
IFS= read -r NUOVA || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; rm -f "$TAKIT_CONSEGNA"; exit 1; }

[ -n "${NUOVA:-}" ] || fine "non è arrivata la password scelta."
nome_libero_per_un_programma "${NOME:-}" || fine "$PROGRAMMA_DIFETTO"
canale_del_programma_valido "${CANALE:-}" || fine "$PROGRAMMA_DIFETTO" \
  "Per un utente creato dal portale nel gruppo \"tak_PROVA Squadra\" il canale è \"PROVA Squadra\"."
direzione_scritta "${COSA:-}" || fine "$PROGRAMMA_DIFETTO" \
  "Un programma che porta dati sulla mappa scrive; uno che consulta soltanto (l'Hub di ICARO in ascolto) legge."
command -v openssl >/dev/null 2>&1 || fine "su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: va prima avviato dalla sua pagina."

echo "== Certificato per il programma \"$NOME\""
if certificato_del_programma_presente "$NOME" && [ -f "$PROGRAMMI/$NOME" ]; then
  echo "  il programma esiste già: preparazione di una nuova copia del suo certificato"
fi
crea_il_programma "$NOME" || fine "$PROGRAMMA_DIFETTO"

echo "  registrazione nel TAK Server, nel canale \"$CANALE\"..."
registra_il_programma "$NOME" "$CANALE" "$DIREZIONE" || fine "$PROGRAMMA_DIFETTO" \
  "Premere di nuovo il pulsante con lo stesso nome: il certificato è già presente, viene ripetuta solo la registrazione."

rm -f "$TAKIT_CONSEGNA"
if ! errore=$(VECCHIA="$PASS_CERT" NUOVA="$NUOVA" openssl pkcs12 -export \
      -in "$FILES/$NOME.pem" -inkey "$FILES/$NOME.key" -certfile "$FILES/ca.pem" -passin env:VECCHIA -passout env:NUOVA \
      -name "$NOME" -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 -out "$TAKIT_CONSEGNA" 2>&1) \
   || ! NUOVA="$NUOVA" openssl pkcs12 -in "$TAKIT_CONSEGNA" -passin env:NUOVA -noout >/dev/null 2>&1; then
  printf '%s\n' "${errore:-}" | tail -n 3 | nascondi
  fine "impossibile preparare il file da consegnare. Il certificato è presente e registrato: riprovare con lo stesso nome."
fi
chmod 600 "$TAKIT_CONSEGNA"
echo
echo "== In breve"
echo "✔ Certificato del programma \"$NOME\" pronto, protetto dalla password impostata. Valido fino al $(scadenza "$FILES/$NOME.pem")."
case "$DIREZIONE" in
  scrive) fa="scrive (senza leggere)" ;;
  legge) fa="legge (senza scrivere)" ;;
  *) fa="legge e scrive" ;;
esac
echo "✔ Nel TAK Server il programma $fa nel solo canale \"$CANALE\". Non è amministratore."
echo "  La password non è stata salvata: in caso di smarrimento, premere di nuovo il pulsante con lo stesso nome."
echo "== Istruzioni"
echo "  - Scaricare il file e consegnarlo al programma insieme alla password. Dentro c'è anche il certificato dell'autorità di questo server."
echo "  - Il programma si collega a takserver.${TAKIT_DOMINIO:-DOMINIO-DEL-SERVER}, porta 8089, con questo certificato."
echo "  - Chi possiede questo file e la password entra in quel canale come il programma: va custodito come una password."
exit 0
