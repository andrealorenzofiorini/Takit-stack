#!/usr/bin/env bash
# Da' al server una memoria di scambio: uno spazio sul disco che il sistema usa quando la memoria vera finisce.
# Senza, in un picco il sistema ferma di colpo un programma (di solito il piu' grosso: il TAK Server).
# Con la memoria di scambio rallenta, ma non lo ferma. Si fa una volta sola; se c'e' gia' non cambia nulla.
# Decisione di Andrea del 18/11/2026: 4 GB (il laboratorio, con 8 GB di memoria, ne era senza).
#
# In piu' dice al sistema di usarla solo quando serve davvero (vm.swappiness=10): con il valore di fabbrica
# sposterebbe sul disco anche pezzi del TAK Server che stanno solo aspettando, e il server sarebbe piu' lento.
set -uo pipefail
FILE=${TAKIT_SCAMBIO_FILE:-/swapfile}
MB=${TAKIT_SCAMBIO_MB:-4096}
MARGINE_MB=${TAKIT_SCAMBIO_MARGINE_MB:-5120}        # quanto disco deve restare libero dopo
FSTAB=${TAKIT_FSTAB:-/etc/fstab}
MEMINFO=${TAKIT_MEMINFO:-/proc/meminfo}
REGOLA=${TAKIT_SCAMBIO_REGOLA:-/etc/sysctl.d/60-takit-scambio.conf}

in_uso_mb() { awk '/^SwapTotal:/ {print int($2 / 1024)}' "$MEMINFO" 2>/dev/null; }
sbagliato() { echo; echo "== In breve"; echo "ERRORE: $1"; shift; for r in "$@"; do echo "  $r"; done; exit 1; }

echo "== Memoria di scambio"
gia=$(in_uso_mb)
if [ "${gia:-0}" -gt 0 ]; then
  echo "  ✔ questo server ha gia' una memoria di scambio: $gia MB"
  echo
  echo "== In breve"
  echo "✔ La memoria di scambio c'e' gia' ($gia MB). Non ho cambiato nulla."
  exit 0
fi

cartella=$(dirname "$FILE")
tipo=$(stat -f -c %T "$cartella" 2>/dev/null)
case "$tipo" in
  btrfs|zfs) sbagliato "il disco di questo server e' di tipo $tipo: li' un file di scambio va fatto in un altro modo." \
                       "Non ho cambiato nulla. Va preparato a mano da chi cura il server." ;;
esac
liberi=$(df -Pm "$cartella" 2>/dev/null | awk 'NR==2 {print $4}')
if [ -z "$liberi" ] || [ "$liberi" -lt $((MB + MARGINE_MB)) ]; then
  sbagliato "sul disco restano ${liberi:-0} MB: per $MB MB di memoria di scambio ne servono almeno $((MB + MARGINE_MB))." \
            "Non ho cambiato nulla."
fi

if [ -e "$FILE" ]; then
  echo "  il file $FILE c'e' gia' ma non e' in uso: provo ad accenderlo cosi' com'e'"
else
  # prima intero e chiuso a tutti, poi preparato: dentro ci finiscono pezzi di memoria
  if ! (umask 077 && fallocate -l "${MB}M" "$FILE") 2>/dev/null; then
    rm -f "$FILE"
    (umask 077 && dd if=/dev/zero of="$FILE" bs=1M count="$MB" status=none) \
      || { rm -f "$FILE"; sbagliato "non sono riuscito a creare il file $FILE." "Non ho cambiato nulla."; }
  fi
  chmod 600 "$FILE"
  mkswap "$FILE" >/dev/null 2>&1 || { rm -f "$FILE"; sbagliato "non sono riuscito a preparare il file $FILE." "L'ho tolto: non ho cambiato nulla."; }
  echo "  ✔ file $FILE creato ($MB MB)"
fi
chmod 600 "$FILE"
if ! swapon "$FILE" 2>/dev/null; then
  sbagliato "il sistema non accetta $FILE come memoria di scambio." \
            "Il file e' rimasto li' e non e' in uso. Prepara un rapporto per l'assistenza e mandalo a chi cura lo stack."
fi
echo "  ✔ memoria di scambio accesa"
# perche' resti anche dopo un riavvio
if ! grep -qE "^[[:space:]]*${FILE//\//\\/}[[:space:]]" "$FSTAB" 2>/dev/null; then
  printf '%s none swap sw 0 0\n' "$FILE" >> "$FSTAB" \
    || sbagliato "la memoria di scambio e' accesa, ma non sono riuscito a scriverla in $FSTAB: al prossimo riavvio non ci sara'." \
                 "Premi di nuovo questo pulsante dopo il riavvio, oppure fallo sistemare da chi cura il server."
  echo "  ✔ scritta in $FSTAB: resta anche dopo un riavvio"
fi
if printf '# Scritto da takit-stack: la memoria di scambio si usa solo quando la memoria vera sta finendo.\nvm.swappiness=10\n' > "$REGOLA" 2>/dev/null \
   && sysctl -q -p "$REGOLA" >/dev/null 2>&1; then
  echo "  ✔ il sistema la usa solo quando serve davvero"
else
  echo "  ! non sono riuscito a dire al sistema di usarla solo quando serve: funziona lo stesso, con la regola di fabbrica"
fi

echo
echo "== In breve"
echo "✔ Il server ha una memoria di scambio di $MB MB. Nel Riepilogo, sotto \"Memoria\", adesso c'e' scritto."
exit 0
