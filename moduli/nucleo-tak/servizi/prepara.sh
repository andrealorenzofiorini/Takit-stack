#!/usr/bin/env bash
# Prepara il TAK Server prima dell'accensione: apre il pacchetto caricato, crea autorita' e certificati (una
# volta sola, con i dati che l'amministratore ha scritto nella console), scrive la configurazione e costruisce
# le due immagini. Lo lancia il motore, come amministratore.
# Si puo' rilanciare: quello che e' gia' fatto non viene rifatto.
# Il pacchetto e' quello in uso (pacchetto-aperto, con il suo nome in .pacchetto). Solo alla prima installazione si
# apre quello caricato nella console: passare a un pacchetto nuovo lo fa il pulsante "Aggiorna il TAK Server al pacchetto
# caricato" (azioni/pacchetto.py), che tiene certificati, configurazione e database e sa tornare indietro.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}"
source "$(dirname "$0")/comune.sh"
QUI_SERVIZI=$(cd "$(dirname "$0")" && pwd)
# Un aggiornamento del pacchetto interrotto proprio mentre scambiava le cartelle (server spento, pulsante oltre il suo
# tempo): qui non si tocca niente, perche' la cartella del pacchetto che manca verrebbe riaperta da capo, con
# certificati nuovi. Con la cartella al suo posto, invece, si prepara quella (anche durante l'aggiornamento: e' lui
# che fa ripartire il TAK Server con il motore).
if [ ! -d "$APERTO" ] && { [ -e "$DIARIO_AGGIORNAMENTO" ] || [ -d "$TAKIT_DATI/nucleo-tak/prima/pacchetto" ] \
                            || [ -d "$TAKIT_DATI/nucleo-tak/tentativo/pacchetto" ]; }; then
  echo "ERRORE: un aggiornamento del pacchetto del TAK Server si e' interrotto a meta'. Nella pagina del TAK Server,"
  echo "  Azioni delicate, \"Torna al pacchetto di prima\": rimette il TAK Server com'era. Non ho toccato niente."
  exit 1
fi
if [ -f "$APERTO/.pacchetto" ]; then
  nome=$(cat "$APERTO/.pacchetto")
else
  : "${TAKIT_PACCHETTO:?manca il pacchetto del TAK Server: va caricato dalla console}"
  nome=$(basename "$TAKIT_PACCHETTO" .zip)
fi
serve_buildkit
# i dati dell'autorita' di certificazione si chiedono prima di installare: senza, non si tocca nulla
if ! dati_dell_autorita; then
  echo "ERRORE: $AUT_DIFETTO"
  exit 1
fi

echo "== Pacchetto"
if [ ! -d "$APERTO" ]; then
  rm -rf "$APERTO.nuovo"
  python3 "$QUI_SERVIZI/pacchetto_tak.py" apri "$TAKIT_PACCHETTO" "$APERTO.nuovo" || exit 1
  echo "$nome" > "$APERTO.nuovo/.pacchetto"
  mv "$APERTO.nuovo" "$APERTO"
  echo "  ✔ pacchetto $nome aperto"
else
  echo "  ✔ pacchetto $nome gia' aperto"
  caricato=$(basename "${TAKIT_PACCHETTO:-}" .zip)
  if [ -n "$caricato" ] && [ "$caricato" != "$nome" ]; then
    echo "! Nella console e' caricato un altro pacchetto ($caricato): il TAK Server resta con questo finche' non premi"
    echo "    \"Aggiorna il TAK Server al pacchetto caricato\" (Azioni delicate, nella pagina del TAK Server)."
  fi
fi
# le immagini di questo pacchetto: di solito si chiamano come lui; un pacchetto ricostruito ha un'etichetta sua
etichetta=$(cat "$APERTO/.etichetta" 2>/dev/null || true)
[ -n "$etichetta" ] || etichetta=$nome
cd "$APERTO"
find tak docker -type f -name "*.sh" -exec chmod u+rx {} +

echo "== Certificati"
if [ -n "$(deposito_del_server)" ] && [ -s "$FILES/admin.pem" ]; then
  echo "  ✔ ci sono gia': non vengono rifatti"
  autorita_sul_disco || true
  if [ "$C_RADICE" != "$AUT_RADICE" ] || [ "$C_INTERMEDIA" != "$AUT_INTERMEDIA" ]; then
    echo "! Sono stati creati con altri dati: $(descrivi_autorita)."
    echo "    Per rifarli con i dati scritti nella console: Azioni delicate, \"Rifai autorita' e certificati\"."
  elif [ "$(deposito_del_server)" != "$NOME_SERVER.jks" ]; then
    echo "! Il certificato del server porta il nome \"takserver\" e non $NOME_SERVER: chi controlla il nome non si collega."
    echo "    Per rifarlo: Azioni delicate, \"Rifai autorita' e certificati\"."
  fi
else
  costruisci_il_contenitore_dei_certificati || exit 1
  crea_certificati || exit 1
fi

echo "== Configurazione"
scrivi_configurazione || exit 1
scrivi_l_elenco || exit 1
permessi_del_pacchetto

echo "== Immagini"
costruisci() {   # nome dell'immagine, file di costruzione, descrizione
  if "$D" image inspect "$1:$etichetta" >/dev/null 2>&1; then
    echo "  ✔ $3: gia' costruita"
  else
    echo "  costruisco $3 (puo' volerci una decina di minuti)..."
    costruzione "$(basename "$1")" -t "$1:$etichetta" -f "$2" . || exit 1
    echo "  ✔ $3: costruita"
  fi
  "$D" tag "$1:$etichetta" "$1:corrente"
}
costruisci takit/tak-db docker/Dockerfile.hardened-takserver-db "il database"
costruisci takit/takserver docker/Dockerfile.hardened-takserver "il TAK Server"

federazione_mai_vuota || exit 1
