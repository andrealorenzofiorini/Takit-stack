#!/usr/bin/env bash
# "Manda un'email di prova dal login" (5/12/2026): il login manda, con le sue impostazioni e dal suo contenitore che
# manda le email (il lavoratore), un'email di prova al primo indirizzo che riceve gli avvisi dello stack. E' la stessa
# strada dell'email di "Password dimenticata?": se questa arriva, arriva anche quella. Usa il comando di Authentik
# "test_email" (stages/email/management/commands/test_email.py). Non cambia nulla.
set -uo pipefail
: "${TAKIT_IMPIANTO:?manca TAKIT_IMPIANTO: questo file lo lancia la console}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/posta.sh"

echo "== In breve"
if [ -z "${TAKIT_POSTA_SERVER:-}" ]; then
  echo "! La posta dello stack non è impostata (o non va verso un fornitore): il login non manda email."
  echo "  Impostala dalla pagina \"Posta di servizio\": il login la prende da solo."
  exit 1
fi
a_chi=$(python3 -I -c 'import json,sys; print((json.load(open(sys.argv[1], encoding="utf-8")).get("posta") or {}).get("destinatari", [""])[0])' \
          "$TAKIT_IMPIANTO" 2>/dev/null) || a_chi=""
if ! [[ $a_chi =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
  echo "ERRORE: nelle impostazioni della posta non trovo a chi mandare la prova. Rifai \"Imposta la posta\"."
  exit 1
fi
uscita=$("$D" exec "$LOGIN_POSTA" ak test_email "$a_chi" </dev/null 2>&1)
codice=$?
if [ "$codice" -eq 0 ] && printf '%s\n' "$uscita" | grep -q "Test email sent to"; then
  echo "✔ Il login ha consegnato a ${TAKIT_POSTA_SERVER} un'email di prova per ${a_chi} (oggetto \"authentik Test-Email\")."
  echo "! Controlla che sia arrivata. Se arriva, arrivano anche le email di \"Password dimenticata?\"."
  exit 0
fi
# Di un errore si dice il tipo, non il testo: quello del fornitore puo' contenere il nome utente.
tipo=$(printf '%s\n' "$uscita" | grep -o -E '(smtplib\.)?SMTP[A-Za-z]*(Error|Exception)|SSLCertVerificationError|SSLError|gaierror|TimeoutError|ConnectionRefusedError|ResultTimeout|OSError' | tail -n 1)
case "$tipo" in
  *SMTPAuthenticationError) perche=RIFIUTATA ;;
  SSLCertVerificationError) perche="CERTIFICATO ALTRO" ;;
  gaierror) perche=NOME ;;
  TimeoutError|ConnectionRefusedError|OSError) perche=NON-RISPONDE ;;
  ResultTimeout) perche="ALTRO il lavoratore del login non ha risposto in tempo" ;;
  "") perche="ALTRO ${uscita:+risposta che non conosco}" ;;
  *) perche="ALTRO $tipo" ;;
esac
[ -n "$uscita" ] || perche=NON-SO
# Il comando di Authentik dice spesso solo che il lavoratore non ha finito in tempo (riprova da solo, per un po'): il
# perche' lo dice meglio il collegamento con il fornitore, aperto da qui come lo apre il login, senza mandare niente.
controlla_la_posta_del_login
case "$POSTA_DEL_LOGIN" in PRONTA|NON-SO) ;; *) perche="$POSTA_DEL_LOGIN" ;; esac
echo "ERRORE: l'email di prova non è partita: $(posta_del_login_in_parole "$perche")."
case "$perche" in
  RIFIUTATA) echo "  Nome utente e chiave sono quelli della pagina \"Posta di servizio\": rifai \"Imposta la posta\" con quelli giusti." ;;
  NON-SO) echo "  Il login non risponde: guarda la sua pagina, poi riprova." ;;
  *) echo "  La pagina \"Posta di servizio\" ha \"Manda un'email di prova\": se quella arriva e questa no, mandami il rapporto." ;;
esac
exit 1
