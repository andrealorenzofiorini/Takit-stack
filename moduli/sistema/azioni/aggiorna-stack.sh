#!/usr/bin/env bash
# Porta lo stack di questo server all'ultima versione pubblicata, dalla console: lancia aggiorna.sh, lo stesso
# comando che si darebbe nel terminale, e poi dice che cosa e' cambiato e di quali moduli si rifa' da sola
# l'installazione. Non tocca moduli, dati, segreti, password: l'installazione la rifa' poi chi lavora per la
# console, appena ripartito con il codice nuovo (dalla alfa.39, richiesta di Andrea del 24/11/2026).
# aggiorna.sh riavvia il servizio che mostra la pagina: per qualche secondo la pagina non risponde, poi
# riprende da sola. Chi esegue questo file e' un altro servizio, e finisce il suo lavoro.
set -uo pipefail
: "${TAKIT_RADICE:?questo file va lanciato dalla console}" "${TAKIT_IMPIANTO:?}"
GIT=${TAKIT_GIT:-git}
MINIMO=${TAKIT_SPAZIO_MINIMO_MB:-300}
# La console lancia questo file dalla cartella del modulo, e la versione nuova puo' toglierla o cambiarle nome:
# si lavora dalla cartella dello stack, che resta.
cd "$TAKIT_RADICE" 2>/dev/null || cd /

echo "== Aggiornamento dello stack"
liberi=$(df -Pm "$TAKIT_RADICE" 2>/dev/null | awk 'NR==2 {print $4}')
if [ -n "$liberi" ] && [ "$liberi" -lt "$MINIMO" ]; then
  echo "ERRORE: sul disco restano $liberi MB: per scaricare la versione nuova ne servono almeno $MINIMO."
  echo "  Va liberato spazio prima. Non ho cambiato nulla."
  exit 1
fi
if ! prima=$("$GIT" -C "$TAKIT_RADICE" rev-parse HEAD 2>/dev/null); then
  echo "ERRORE: lo stack di questo server non e' stato scaricato con git: da qui non si puo' aggiornare."
  exit 1
fi
# Le righe di aggiorna.sh escono mentre lavora, cosi' la pagina fa vedere a che punto e'; si tengono anche da
# parte, per ripetere in fondo il motivo di un errore. Da un pulsante non c'e' nessuno a cui chiedere nome e
# password: se il repository li vuole, git deve dire subito che non li ha, invece di aspettare.
export GIT_TERMINAL_PROMPT=0
registro=$(mktemp "${TMPDIR:-/tmp}/takit-aggiorna.XXXXXX")
trap 'rm -f "$registro"' EXIT
bash "$TAKIT_RADICE/aggiorna.sh" 2>&1 | tee "$registro"
codice=${PIPESTATUS[0]}
uscita=$(cat "$registro")
if [ "$codice" -ne 0 ]; then
  # il motivo lo ha detto aggiorna.sh: lo si ripete qui, dove la pagina lo mostra per primo
  motivo=$(printf '%s\n' "$uscita" | sed -n 's/^ERRORE: *//p' | head -n 1)
  echo
  echo "== In breve"
  echo "ERRORE: l'aggiornamento non e' riuscito${motivo:+: $motivo}"
  echo "  Lo stack e' rimasto com'era."
  exit 1
fi
dopo=$("$GIT" -C "$TAKIT_RADICE" rev-parse HEAD 2>/dev/null) || dopo=$prima

echo
echo "== In breve"
if [ "$prima" = "$dopo" ]; then
  echo "✔ Lo stack era gia' all'ultima versione (${dopo:0:7})."
  exit 0
fi
echo "✔ Stack aggiornato dalla versione ${prima:0:7} alla ${dopo:0:7}."
echo "Che cosa e' cambiato:"
"$GIT" -C "$TAKIT_RADICE" log --format='  - %s' "$prima..$dopo" 2>/dev/null | head -n 12
# I moduli installati e accesi di cui questa versione cambia l'installazione: i file della cartella "servizi" (che
# cosa si accende e come si prepara). Per loro si rifa' da sola "Aggiorna l'installazione". La scheda e i pulsanti di
# un modulo (modulo.json, azioni/) vengono letti dal disco ogni volta: se cambiano solo quelli non c'e' niente da fare.
cambiati=$("$GIT" -C "$TAKIT_RADICE" diff --name-only "$prima" "$dopo" -- moduli 2>/dev/null | awk -F/ 'NF>3 && $3=="servizi" {print $2}' | sort -u)
da_premere=$(CAMBIATI="$cambiati" python3 -I - "$TAKIT_IMPIANTO" "$TAKIT_RADICE" <<'FINE_PYTHON' 2>/dev/null
import json, os, sys
impianto, radice = sys.argv[1], sys.argv[2]
try:
    lavoro = json.load(open(impianto, encoding="utf-8"))["lavoro"]
    installati = json.load(open(os.path.join(lavoro, "installati.json"), encoding="utf-8"))
except (OSError, ValueError, KeyError):
    installati = {}
nomi = []
for mid in os.environ.get("CAMBIATI", "").split():
    if isinstance(installati.get(mid), dict) and installati[mid].get("acceso"):
        try:
            nomi.append(json.load(open(os.path.join(radice, "moduli", mid, "modulo.json"), encoding="utf-8"))["nome"])
        except (OSError, ValueError, KeyError):
            nomi.append(mid)
print(", ".join(nomi))
FINE_PYTHON
)
if [ -n "$da_premere" ]; then
  echo "Questa versione cambia il modo in cui sono installati: $da_premere."
  echo "  La console rifa' da sola la loro installazione, una dopo l'altra, appena ripartita: lo vedi nel Riepilogo."
  echo "  Se una non riesce resta in \"Da fare\", con il pulsante per riprovare, e arriva un'email."
else
  echo "L'installazione dei moduli non cambia: non serve altro."
fi
exit 0
