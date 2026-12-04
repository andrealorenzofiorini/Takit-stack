#!/usr/bin/env bash
# "Scarica la password del primo amministratore": su un server nuovo il primo amministratore del login (akadmin) lo
# crea lo stack, con una password a caso (vedi servizi/primo-amministratore.sh). Qui la si scarica, in un file che la
# console lascia prendere una volta sola, per entrare e cambiarla. Se e' gia' stata cambiata non consegna niente.
set -uo pipefail
: "${TAKIT_SEGRETI:?manca TAKIT_SEGRETI: questo file lo lancia la console}" "${TAKIT_CONSEGNA:?manca TAKIT_CONSEGNA}"
source "$(cd "$(dirname "$0")" && pwd)/../servizi/primo-amministratore.sh"

indirizzo=${TAKIT_PAGINA:-https://authentik.${TAKIT_DOMINIO:-}}
stato_del_primo_amministratore
echo "== In breve"
case "$PRIMO_AMMINISTRATORE" in
  FABBRICA)
    umask 077
    {
      echo "takit - primo amministratore del login"
      echo
      echo "Indirizzo:    ${indirizzo%/}/"
      echo "Nome utente:  akadmin"
      echo "Password:     $(password_di_fabbrica)"
      echo
      echo "Cambiala subito: entra, apri le impostazioni del tuo utente (l'ingranaggio in alto a destra) e scegli"
      echo "\"Cambia password\". Finche' non la cambi, chi ha questo file entra come amministratore di tutto."
      echo "Dopo averla cambiata, cancella questo file."
    } > "$TAKIT_CONSEGNA"
    echo "✔ Pronta da scaricare: nome utente akadmin e la password di fabbrica. Entra da ${indirizzo%/}/ e cambiala subito."
    exit 0 ;;
  CAMBIATA)
    echo "! Non c'è niente da scaricare: il primo amministratore (akadmin) ha già una password sua, diversa da quella di"
    echo "  fabbrica. Se l'hai persa: entra con un altro amministratore, oppure chiedi a chi cura lo stack."
    exit 1 ;;
  SENZA)
    echo "! Il primo amministratore (akadmin) non ha ancora una password: la pagina della prima impostazione del login è"
    echo "  aperta a chiunque. Aprila tu adesso e scegline una: ${indirizzo%/}/if/flow/initial-setup/"
    exit 1 ;;
  MANCA)
    echo "! Nel login non c'è l'utente akadmin: non c'è niente da scaricare."
    exit 1 ;;
  PRESTO)
    echo "! Il login non ha ancora creato il primo amministratore: al primo avvio gli servono alcuni minuti. Riprova"
    echo "  tra un paio di minuti."
    exit 1 ;;
  *)
    echo "ERRORE: il login non mi ha risposto, quindi non so com'è messo il primo amministratore. Controlla che Login unico"
    echo "  sia acceso e riprova tra un minuto."
    exit 1 ;;
esac
