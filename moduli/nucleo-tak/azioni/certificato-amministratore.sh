#!/usr/bin/env bash
# Prepara per l'amministratore una copia del suo certificato del TAK Server, protetta dalla password che ha
# appena scelto nella console. Il certificato vero resta dov'e', protetto da un segreto del server che non esce.
# Lo lancia la console: la password arriva sulla prima riga dell'ingresso, il file va scritto in TAKIT_CONSEGNA.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_CONSEGNA:?}"
FILES="$TAKIT_DATI/nucleo-tak/pacchetto-aperto/tak/certs/files"
umask 077

IFS= read -r NUOVA || true
[ -n "${NUOVA:-}" ] || { echo "ERRORE: non è arrivata la password scelta."; exit 1; }
VECCHIA=$(sed -n 's/^TAK_CERT_PASSWORD=//p' "$TAKIT_SEGRETI" | head -n 1)
[ -n "$VECCHIA" ] || { echo "ERRORE: tra i segreti manca quello dei certificati del TAK Server."; exit 1; }
for f in admin.pem admin.key; do
  [ -s "$FILES/$f" ] || { echo "ERRORE: certificato dell'amministratore non trovato ($f): occorre prima installare il TAK Server."; exit 1; }
done
command -v openssl >/dev/null 2>&1 || { echo "ERRORE: su questo server manca openssl."; exit 1; }

# Le due password passano dall'ambiente del solo comando openssl, mai dalla riga di comando.
# La cifratura scelta (3DES) e' quella che importano tutti: Windows, macOS, iOS, Android, Firefox, Chrome.
# Quella piu' recente di openssl viene rifiutata da alcuni sistemi con "password sbagliata" anche se e' giusta.
rm -f "$TAKIT_CONSEGNA"
if ! errore=$(VECCHIA="$VECCHIA" NUOVA="$NUOVA" openssl pkcs12 -export \
      -in "$FILES/admin.pem" -inkey "$FILES/admin.key" -passin env:VECCHIA -passout env:NUOVA \
      -name "Amministratore TAK Server" -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 \
      -out "$TAKIT_CONSEGNA" 2>&1); then
  rm -f "$TAKIT_CONSEGNA"
  echo "ERRORE: impossibile preparare il certificato."
  printf '%s\n' "$errore" | tail -n 3
  exit 1
fi
# la prova: il file appena fatto si riapre con la password scelta
if ! NUOVA="$NUOVA" openssl pkcs12 -in "$TAKIT_CONSEGNA" -passin env:NUOVA -noout >/dev/null 2>&1; then
  rm -f "$TAKIT_CONSEGNA"
  echo "ERRORE: il certificato preparato non si apre con la password impostata. Non viene consegnato: riprovare."
  exit 1
fi
chmod 600 "$TAKIT_CONSEGNA"
scade=$(openssl x509 -in "$FILES/admin.pem" -noout -enddate 2>/dev/null | sed 's/^notAfter=//') || scade=""
[ -z "$scade" ] || scade=$(date -u -d "$scade" '+%-d/%-m/%Y' 2>/dev/null || printf '%s' "$scade")

echo "== In breve"
echo "✔ Certificato dell'amministratore preparato e protetto dalla password impostata."
[ -z "$scade" ] || echo "  Valido fino al $scade."
echo "  In caso di smarrimento della password, premere di nuovo questo pulsante e impostarne un'altra: non è stata salvata da nessuna parte."
echo "== Istruzioni"
echo "  - Scaricare il file e importarlo nel browser (in Firefox: Impostazioni, Certificati, Importa) oppure nel computer con un doppio clic."
echo "  - Poi aprire https://takserver.${TAKIT_DOMINIO:-DOMINIO-DEL-SERVER}:8443 e, quando il browser lo chiede, scegliere questo certificato."
echo "  - Il browser avvisa che non riconosce il certificato del server: per ora è previsto, si può proseguire."
