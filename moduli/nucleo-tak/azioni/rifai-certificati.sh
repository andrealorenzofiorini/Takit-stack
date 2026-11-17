#!/usr/bin/env bash
# Rifa' da capo autorita' radice, autorita' intermedia e certificati del TAK Server con i dati scritti nella
# console, poi riavvia il server e registra di nuovo l'amministratore. I certificati di prima vengono messi da
# parte, non cancellati. Dopo, ogni dispositivo gia' collegato deve rifare l'arruolamento.
# Lo lancia la console, dalle azioni delicate, dopo una conferma.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
source "$QUI/../servizi/comune.sh"
SERVER=takit-nucleo-tak-server-1

[ -d "$APERTO/tak/certs" ] || { echo "ERRORE: il TAK Server non e' ancora stato installato: i certificati si creano all'installazione."; exit 1; }
if ! dati_dell_autorita; then
  echo "ERRORE: $AUT_DIFETTO"
  exit 1
fi
serve_buildkit
cd "$APERTO"

# La parte lenta si fa prima di toccare qualunque cosa: se qui si ferma, il server resta com'era.
echo "== Preparazione"
costruisci_il_contenitore_dei_certificati || exit 1
echo "  ✔ pronto il contenitore che crea i certificati"

echo "== Certificati di prima"
vecchi=""
if [ -d "$FILES" ]; then
  autorita_sul_disco || true
  vecchi="$TAKIT_DATI/nucleo-tak/certificati-di-prima/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$(dirname "$vecchi")"
  chmod 700 "$(dirname "$vecchi")"
  mv "$FILES" "$vecchi"
  echo "  ✔ messi da parte ($(descrivi_autorita))"
  echo "  dove: $vecchi"
else
  echo "  non ce n'erano"
fi
rimetti() {   # se qualcosa va male, tornano quelli di prima: il server resta com'era
  rm -rf "$FILES"
  if [ -n "$vecchi" ]; then mv "$vecchi" "$FILES" && echo "! Ho rimesso i certificati di prima: non e' cambiato nulla."; fi
}

echo "== Autorita' e certificati"
if ! crea_certificati; then
  rimetti
  exit 1
fi

echo "== Configurazione"
if ! scrivi_configurazione; then
  rimetti
  scrivi_configurazione >/dev/null 2>&1 || true
  exit 1
fi
permessi_del_pacchetto

if "$D" inspect "$SERVER" >/dev/null 2>&1; then
  echo "== Riavvio"
  echo "  riavvio il TAK Server con i certificati nuovi..."
  "$D" restart "$SERVER" >/dev/null || { echo "ERRORE: non riesco a riavviare il TAK Server. Prova con \"Riavvia\" nella sua pagina."; exit 1; }
  sleep 10    # la porta di prima resta aperta qualche istante: si aspetta che il server sia davvero ripartito
  TAKIT_DOCKER="$D" bash "$QUI/../servizi/dopo.sh" || exit 1
fi

echo "== In breve"
echo "✔ Autorita' radice \"$C_RADICE\" e intermedia \"$C_INTERMEDIA\" create con i dati scritti nella console."
echo "✔ Certificati del server e dell'amministratore rifatti, firmati dall'intermedia."
echo "! Il certificato dell'amministratore di prima non vale piu': preparane uno nuovo con \"Consegna il certificato dell'amministratore\"."
echo "! Ogni dispositivo collegato con i certificati di prima deve rifare l'arruolamento."
