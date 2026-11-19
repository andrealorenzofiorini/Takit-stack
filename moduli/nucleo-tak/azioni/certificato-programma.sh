#!/usr/bin/env bash
# Crea il certificato con cui un programma (un sensore, un ponte verso un altro sistema, uno strumento di
# prova) si collega al TAK Server, e lo consegna in un file .p12 protetto da una password scelta adesso.
# Riceve tre righe: il nome del programma, il canale in cui puo' leggere e scrivere, la password del file.
#
# Che cosa fa, nell'ordine:
#   1. crea il certificato con lo script ufficiale del pacchetto (./makeCert.sh client <nome>), nel contenitore
#      ufficiale dei certificati, senza rete: lo firma l'autorita' intermedia di questo server;
#   2. lo registra nel TAK Server con il comando della guida (UserManager.jar certmod -g <canale>): il programma
#      entra in quel solo canale. NON e' amministratore: non vede la pagina di amministrazione e non gli altri canali;
#   3. prepara il file .p12 con dentro anche il certificato dell'autorita', e lo consegna una volta sola.
# Non cambia di chi il server si fida e non tocca i certificati che ci sono gia'. Se il programma esiste gia'
# (creato da questo pulsante) ne consegna una copia nuova e gli rimette il canale scritto adesso.
# Togliere l'accesso a un programma: azioni/togli-programma.sh. Revocare un certificato non e' ancora scritto.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_CONSEGNA:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
source "$QUI/../servizi/per-i-servizi.sh"          # da li' viene il comando che crea un certificato
umask 077
PROGRAMMI="$TAKIT_DATI/nucleo-tak/programmi"       # quali certificati sono di un programma creato da qui

IFS= read -r NOME || true
IFS= read -r CANALE || true
IFS= read -r NUOVA || true
fine() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; rm -f "$TAKIT_CONSEGNA"; exit 1; }

[ -n "${NUOVA:-}" ] || fine "non è arrivata la password scelta."
[[ "${NOME:-}" =~ ^[A-Za-z][A-Za-z0-9-]{4,39}$ ]] || fine "il nome del programma deve avere da 5 a 40 caratteri, solo lettere senza accento, cifre e trattini, e cominciare con una lettera."
[[ "${CANALE:-}" =~ ^[A-Za-z0-9][A-Za-z0-9\ _.-]{0,62}$ ]] || fine "il canale va scritto come si legge nel TAK Server: lettere senza accento, cifre, spazi, punti e trattini." \
  "Per un utente creato dal portale nel gruppo \"tak_PROVA Squadra\" il canale è \"PROVA Squadra\"."
minuscolo=$(printf '%s' "$NOME" | tr 'A-Z' 'a-z')
case "$minuscolo" in
  admin|root|ca|user|takserver*|takit-*|letsencrypt*|truststore*|fed-truststore*|intermediate*|"$(printf '%s' "${TAKIT_RISPOSTA_RADICE:-}" | tr 'A-Z' 'a-z')"|"$(printf '%s' "${TAKIT_RISPOSTA_INTERMEDIA:-}" | tr 'A-Z' 'a-z')")
    fine "\"$NOME\" è un nome che il TAK Server o lo stack usano già per sé: scegline un altro." ;;
esac
command -v openssl >/dev/null 2>&1 || fine "su questo server manca openssl."
"$D" inspect "$SERVER" >/dev/null 2>&1 || fine "il TAK Server non è acceso: prima va acceso dalla sua pagina."

echo "== Certificato per il programma \"$NOME\""
if [ -e "$FILES/$NOME.pem" ] || [ -e "$FILES/$NOME.key" ] || [ -e "$FILES/$NOME.p12" ]; then
  [ -f "$PROGRAMMI/$NOME" ] || fine "esiste già un certificato che si chiama \"$NOME\" e non è stato creato da questo pulsante: scegli un altro nome."
  echo "  il programma esiste già: preparo una copia nuova del suo certificato"
else
  dati_dell_autorita || fine "non posso creare il certificato: $AUT_DIFETTO"
  if ! "$D" image inspect takit/tak-ca:corrente >/dev/null 2>&1; then
    (cd "$APERTO" && costruisci_il_contenitore_dei_certificati) || fine "non sono riuscito a preparare il contenitore dei certificati."
  fi
  echo "  creo il certificato con lo script del pacchetto..."
  if ! CAPASS="$PASS_CERT" STATE="$AUT_REGIONE" CITY="$AUT_CITTA" ORGANIZATION="$AUT_ORG" \
       ORGANIZATIONAL_UNIT="$AUT_UNITA" NOME="$NOME" \
       "$D" run --rm --network none --user 0:0 --entrypoint /bin/bash \
         -e CAPASS -e STATE -e CITY -e ORGANIZATION -e ORGANIZATIONAL_UNIT -e NOME \
         -v "$FILES:/tak/certs/files" takit/tak-ca:corrente -c "$COMANDO_DEL_CERTIFICATO" \
         > "$REGISTRI/certificato-programma.log" 2>&1; then
    tail -n 12 "$REGISTRI/certificato-programma.log" | nascondi
    fine "lo script del pacchetto non ha creato il certificato. Le ultime righe sono qui sopra."
  fi
  permessi_del_pacchetto
fi
[ -s "$FILES/$NOME.pem" ] && [ -s "$FILES/$NOME.key" ] || fine "il certificato di \"$NOME\" non c'è, anche se lo script non ha dato errori."
mkdir -p "$PROGRAMMI" && chmod 700 "$PROGRAMMI"

echo "  lo registro nel TAK Server, nel canale \"$CANALE\"..."
registrato=""
for _ in 1 2 3; do
  if "$D" exec -e NOME="$NOME" -e CANALE="$CANALE" "$SERVER" bash -c 'cd /opt/tak && java -jar utils/UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"' >/dev/null 2>&1; then
    registrato=si; break
  fi
  sleep "${TAKIT_ATTESA_PARTI:-10}"
done
[ -n "$registrato" ] || fine "il certificato è stato creato ma il TAK Server non l'ha registrato." \
  "Premi di nuovo il pulsante con lo stesso nome: il certificato c'è già, riprova solo la registrazione."
printf '%s\n' "$CANALE" > "$PROGRAMMI/$NOME"
rm -f "$PROGRAMMI/$NOME.tolto"          # se gli era stato tolto l'accesso, adesso e' rientrato

rm -f "$TAKIT_CONSEGNA"
if ! errore=$(VECCHIA="$PASS_CERT" NUOVA="$NUOVA" openssl pkcs12 -export \
      -in "$FILES/$NOME.pem" -inkey "$FILES/$NOME.key" -certfile "$FILES/ca.pem" -passin env:VECCHIA -passout env:NUOVA \
      -name "$NOME" -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 -out "$TAKIT_CONSEGNA" 2>&1) \
   || ! NUOVA="$NUOVA" openssl pkcs12 -in "$TAKIT_CONSEGNA" -passin env:NUOVA -noout >/dev/null 2>&1; then
  printf '%s\n' "${errore:-}" | tail -n 3 | nascondi
  fine "non sono riuscito a preparare il file da consegnare. Il certificato c'è ed è registrato: riprova con lo stesso nome."
fi
chmod 600 "$TAKIT_CONSEGNA"
echo
echo "== In breve"
echo "✔ Certificato del programma \"$NOME\" pronto, protetto dalla password che hai scelto. Vale fino al $(scadenza "$FILES/$NOME.pem")."
echo "✔ Nel TAK Server il programma legge e scrive nel solo canale \"$CANALE\". Non è amministratore."
echo "  La password non è stata salvata: se la dimentichi, premi di nuovo il pulsante con lo stesso nome."
echo "== Come si usa"
echo "  - Scarica il file e dallo al programma insieme alla password. Dentro c'è anche il certificato dell'autorità di questo server."
echo "  - Il programma si collega a takserver.${TAKIT_DOMINIO:-IL-TUO-DOMINIO}, porta 8089, con questo certificato."
echo "  - Chi ha questo file e la password entra in quel canale come il programma: va custodito come una password."
exit 0
