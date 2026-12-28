#!/usr/bin/env bash
# "Scarica le istruzioni per i telefoni": indirizzo, porta e come si entra. Non contiene segreti.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_CONSEGNA:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
cat > "$TAKIT_CONSEGNA" <<FINE || exit 1
VOCE (Mumble)

Indirizzo:     $NOME_VOCE
Porta:         64738
Nome utente:   quello del portale (oppure il nominativo radio registrato nel portale)
Password:      quella del portale

1. Installare un'app per Mumble: Mumla (Android), "Mumble (new)" (iPhone), Mumble (computer).
2. Aggiungere un server con i dati qui sopra.
3. Nelle impostazioni dell'app scegliere "push-to-talk": si trasmette solo tenendo premuto il tasto.
4. Entrare in uno dei propri canali. Sono gli stessi di TAK; nel canale di ingresso non si parla.

Con X Voice (dentro OmniTAK su iPhone, o accanto ad ATAK su Android) non serve scrivere niente: riconosce il
telefono dal certificato TAK preso con il QR di arruolamento.

Si vedono i nomi di tutti i canali, ma si entra solo in quelli assegnati. Per averne un altro va chiesto a chi
gestisce il portale.
Un telefono perso va segnalato subito a chi gestisce il portale.
La voce passa da internet: senza copertura dati non funziona. Non sostituisce la radio.
FINE
echo "== In breve"
echo "✔ File pronto. Non contiene password: si entra con l'account del portale."
