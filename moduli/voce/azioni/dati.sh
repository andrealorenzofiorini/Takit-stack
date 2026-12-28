#!/usr/bin/env bash
# "Scarica i dati per i telefoni": indirizzo, porta e password, nel file da consegnare. La password sta solo li'.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_CONSEGNA:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
password=$(segreto VOCE_PASSWORD)
[ -n "$password" ] || { echo "== In breve"; echo "ERRORE: tra i segreti manca la password della voce. Ripetere l'installazione del modulo."; exit 1; }
( umask 077; cat > "$TAKIT_CONSEGNA" ) <<FINE || exit 1
VOCE (Mumble)

Indirizzo:  $NOME_VOCE
Porta:      64738
Password:   $password
Nome:       il proprio nominativo, lo stesso di TAK

1. Installare un'app per Mumble: Mumla (Android), "Mumble (new)" (iPhone), Mumble (computer).
2. Aggiungere un server con i dati qui sopra.
3. Nelle impostazioni dell'app scegliere "push-to-talk": si trasmette solo tenendo premuto il tasto.
4. Entrare nel canale della propria squadra.

La voce passa da internet: senza copertura dati non funziona. Non sostituisce la radio.
La password è unica per tutti: se un telefono si perde va cambiata.
FINE
echo "== In breve"
echo "✔ File pronto. Contiene la password della voce: consegnarlo solo a chi deve parlare."
