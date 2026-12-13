#!/usr/bin/env bash
# "Invia un'email di prova dal login" (5/12/2026): il login manda, con le sue impostazioni e dal suo contenitore che
# manda le email (il lavoratore), un'email di prova al primo indirizzo che riceve gli avvisi dello stack. E' la stessa
# strada dell'email di "Password dimenticata?": se questa arriva, arriva anche quella. L'email e' quella del comando di
# Authentik "test_email", mandata subito invece che messa in coda (vedi manda_la_prova_dal_login). Non cambia nulla.
set -uo pipefail
: "${TAKIT_IMPIANTO:?manca TAKIT_IMPIANTO: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/posta.sh"

echo "== In breve"
if [ -z "${TAKIT_POSTA_SERVER:-}" ]; then
  echo "! La posta dello stack non è configurata (o non usa un fornitore): il login non invia email."
  echo "  Configurarla dalla pagina \"Posta di servizio\": il login la usa automaticamente."
  exit 1
fi
a_chi=$(python3 -I -c 'import json,sys; print((json.load(open(sys.argv[1], encoding="utf-8")).get("posta") or {}).get("destinatari", [""])[0])' \
          "$TAKIT_IMPIANTO" 2>/dev/null) || a_chi=""
if ! [[ $a_chi =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
  echo "ERRORE: nelle impostazioni della posta mancano i destinatari della prova. Ripetere \"Configura la posta\"."
  exit 1
fi
manda_la_prova_dal_login "$a_chi"
if [ "$INVIO" = "MANDATA" ]; then
  echo "✔ Il login ha consegnato a ${TAKIT_POSTA_SERVER} un'email di prova per ${a_chi} (oggetto \"authentik Test-Email\")."
  echo "! Verificare che sia arrivata. Se arriva, arrivano anche le email di \"Password dimenticata?\"."
  exit 0
fi
echo "ERRORE: invio dell'email di prova non riuscito: $(posta_del_login_in_parole "$INVIO")."
case "$INVIO" in
  RIFIUTATA) echo "  Nome utente e chiave sono quelli della pagina \"Posta di servizio\": ripetere \"Configura la posta\" con quelli corretti." ;;
  MITTENTE) echo "  Presso il fornitore, l'indirizzo mittente deve essere tra quelli verificati; poi ripetere \"Configura la posta\"." ;;
  NON-SO) echo "  Il login non risponde: verificare la sua pagina, poi riprovare." ;;
  *) echo "  La pagina \"Posta di servizio\" ha \"Invia un'email di prova\": se quella arriva e questa no, inviare il rapporto ai manutentori dello stack." ;;
esac
exit 1
