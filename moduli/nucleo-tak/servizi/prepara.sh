#!/usr/bin/env bash
# Prepara il TAK Server prima dell'accensione: apre il pacchetto caricato, crea autorita' e certificati (una
# volta sola, con i dati che l'amministratore ha scritto nella console), scrive la configurazione e costruisce
# le due immagini. Lo lancia il motore, come amministratore.
# Si puo' rilanciare: quello che e' gia' fatto non viene rifatto.
set -euo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia il motore}" "${TAKIT_SEGRETI:?}" "${TAKIT_PACCHETTO:?}"
source "$(dirname "$0")/comune.sh"
nome=$(basename "$TAKIT_PACCHETTO" .zip)
serve_buildkit
# i dati dell'autorita' di certificazione si chiedono prima di installare: senza, non si tocca nulla
if ! dati_dell_autorita; then
  echo "ERRORE: $AUT_DIFETTO"
  exit 1
fi

echo "== Pacchetto"
if [ -d "$APERTO" ] && [ "$(cat "$APERTO/.pacchetto" 2>/dev/null)" != "$nome" ]; then
  echo "ERRORE: il TAK Server e' gia' stato preparato con un altro pacchetto ($(cat "$APERTO/.pacchetto" 2>/dev/null))."
  echo "  Passare a un pacchetto nuovo conservando certificati e dati non e' ancora previsto."
  exit 1
fi
if [ ! -d "$APERTO" ]; then
  rm -rf "$APERTO.nuovo"
  python3 - "$TAKIT_PACCHETTO" "$APERTO.nuovo" <<'PY'
import os, sys, zipfile
sorgente, destinazione = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(sorgente) as z:
    nomi = z.namelist()
    cima = {n.split("/")[0] for n in nomi}
    taglio = len(cima.pop()) + 1 if len(cima) == 1 else 0      # di solito tutto sta in una cartella sola
    radice = os.path.realpath(destinazione)
    for voce in z.infolist():
        dentro = voce.filename[taglio:]
        if not dentro:
            continue
        arrivo = os.path.realpath(os.path.join(radice, dentro))
        if not arrivo.startswith(radice + os.sep):
            sys.exit("ERRORE: il pacchetto contiene un percorso che esce dalla sua cartella")
        if voce.is_dir():
            os.makedirs(arrivo, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(arrivo), exist_ok=True)
        with z.open(voce) as da, open(arrivo, "wb") as a:
            while True:
                pezzo = da.read(1 << 20)
                if not pezzo:
                    break
                a.write(pezzo)
PY
  echo "$nome" > "$APERTO.nuovo/.pacchetto"
  mv "$APERTO.nuovo" "$APERTO"
  echo "  ✔ pacchetto $nome aperto"
else
  echo "  ✔ pacchetto $nome gia' aperto"
fi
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
  if "$D" image inspect "$1:$nome" >/dev/null 2>&1; then
    echo "  ✔ $3: gia' costruita"
  else
    echo "  costruisco $3 (puo' volerci una decina di minuti)..."
    costruzione "$(basename "$1")" -t "$1:$nome" -f "$2" . || exit 1
    echo "  ✔ $3: costruita"
  fi
  "$D" tag "$1:$nome" "$1:corrente"
}
costruisci takit/tak-db docker/Dockerfile.hardened-takserver-db "il database"
costruisci takit/takserver docker/Dockerfile.hardened-takserver "il TAK Server"
