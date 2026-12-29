#!/usr/bin/env bash
# "Crea l'indirizzo per un drone": il nome arriva sull'ingresso; il foglio con l'indirizzo completo va in TAKIT_CONSEGNA.
# La password compare solo li': sul server ne resta l'impronta.
set -uo pipefail
: "${TAKIT_DATI:?manca TAKIT_DATI: questo file lo lancia la console}" "${TAKIT_SEGRETI:?}" "${TAKIT_DOMINIO:?}" "${TAKIT_CONSEGNA:?}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/comune.sh"
umask 077
IFS= read -r DRONE || true
DRONE=$(printf '%s' "${DRONE:-}" | tr '[:upper:]' '[:lower:]')
fine() { echo "== In breve"; echo "ERRORE: $1"; exit 1; }

acceso || fine "Impossibile creare l'indirizzo: il server dei video è spento. Premere \"Riavvia\" in questa pagina e riprovare. Nessuna modifica."
errori=$(mktemp) || fine "Impossibile creare un file temporaneo. Nessuna modifica."
if ! PASSWORD=$(video aggiungi "$DRONE" 2>"$errori"); then
  motivo=$(tail -n 1 "$errori"); rm -f "$errori"
  fine "Impossibile creare l'indirizzo: ${motivo:-motivo sconosciuto}."
fi
rm -f "$errori"
cat > "$TAKIT_CONSEGNA" <<FINE || fine "Impossibile scrivere il foglio per il pilota: ripetere l'operazione."
VIDEO DEL DRONE "$DRONE"

Indirizzo RTMP (DJI Fly, DJI Pilot 2), da incollare in un'unica riga:

rtmp://$NOME_VIDEO:1935/live/$DRONE?user=$DRONE&pass=$PASSWORD

Indirizzo RTSP (UAS Relay e altre app che trasmettono in RTSP, con trasporto TCP):

rtsp://$DRONE:$PASSWORD@$NOME_VIDEO:8554/live/$DRONE

Con DJI Fly (i nomi delle voci possono cambiare con la versione)
1. A terra, con drone e radiocomando accesi, aprire la vista di volo.
2. Trasmissione, Piattaforme di live streaming, RTMP.
3. Incollare l'indirizzo RTMP. Se l'app fa scegliere il formato video, scegliere H.264.
4. Partire con la qualità più bassa e avviare la diretta.
5. Prima di decollare, far controllare sul pannello DRONI di ICARO che l'immagine si muova.

In ICARO Web
Se il drone non compare da solo: pannello DRONI, pulsante +, nome del flusso: live/$DRONE

Da sapere
- Questo indirizzo contiene una password: chi lo possiede può trasmettere al posto del drone. Non va messo in chat né
  in una schermata.
- Il video e la password viaggiano senza cifratura fino al server.
- Senza copertura dati, dove si trova il pilota, il video non parte.
FINE
[ -z "${TAKIT_CONSEGNA_NOME:-}" ] || printf 'video-drone-%s.txt\n' "$DRONE" > "$TAKIT_CONSEGNA_NOME"
echo "== In breve"
echo "✔ Indirizzo del drone \"$DRONE\" pronto nel foglio da scaricare: è l'unico posto in cui compare la password."
echo "  Eventuali indirizzi creati prima per questo drone non valgono più. Nome del flusso in ICARO: live/$DRONE"
exit 0
