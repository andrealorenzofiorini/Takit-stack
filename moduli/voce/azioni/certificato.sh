#!/usr/bin/env bash
# "Aggiorna il certificato della voce": prende dall'ingresso quello piu' recente. Mumble lo rilegge con un segnale
# (SIGUSR1, vedi rileggi_il_certificato), senza scollegare nessuno. Rinfresca anche i certificati del TAK Server. Lo preme anche lo stack, ogni notte: se non c'e' niente da fare non dice niente.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
DI_NOTTE=${TAKIT_DI_NOTTE:-}
if ! acceso; then
  [ -n "$DI_NOTTE" ] && exit 0
  echo "== In breve"; echo "ERRORE: il server della voce è spento. Premere \"Riavvia\" in questa pagina."
  exit 1
fi
if ! prendi_dal_tak; then
  echo "== In breve"
  echo "ERRORE: impossibile leggere i certificati del TAK Server: restano in uso quelli di prima. Aprire la pagina del TAK Server e premere \"Aggiorna l'installazione\"."
  exit 1
fi
if ! prendi_il_certificato; then
  [ -n "$DI_NOTTE" ] && openssl x509 -in "$IMPOSTAZIONI/certificato.pem" -noout -checkend 1296000 >/dev/null 2>&1 && exit 0
  echo "== In breve"
  echo "ERRORE: impossibile prendere dall'ingresso il certificato pubblico per $NOME_VOCE. Quello in uso vale fino al $(scadenza "$IMPOSTAZIONI/certificato.pem")."
  exit 1
fi
# anche quando il file era gia' nuovo: il segnale e' innocuo, e rimedia a un giro interrotto a meta'
if ! rileggi_il_certificato; then
  echo "== In breve"
  echo "ERRORE: il certificato è aggiornato, ma il server della voce non lo ha riletto. Premere \"Riavvia\" in questa pagina."
  exit 1
fi
[ -n "$DI_NOTTE" ] && [ -z "$CERTIFICATO_CAMBIATO" ] && exit 0
echo "== In breve"
if [ -n "$CERTIFICATO_CAMBIATO" ]; then
  echo "✔ Nuovo certificato in uso, valido fino al $(scadenza "$IMPOSTAZIONI/certificato.pem"). Nessuno è stato scollegato."
else
  echo "✔ Il certificato in uso è già il più recente (valido fino al $(scadenza "$IMPOSTAZIONI/certificato.pem"))."
fi
