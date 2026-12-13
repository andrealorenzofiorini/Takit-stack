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
  echo "  Occorre prima liberare spazio. Nessuna modifica."
  exit 1
fi
if ! prima=$("$GIT" -C "$TAKIT_RADICE" rev-parse HEAD 2>/dev/null); then
  echo "ERRORE: lo stack di questo server non e' stato scaricato con git: da qui non si puo' aggiornare."
  exit 1
fi
export GIT_TERMINAL_PROMPT=0

# I moduli accesi su questo server tra quelli di cui una versione cambia l'installazione: i file della cartella
# "servizi" (che cosa si accende e come si prepara). La scheda e i pulsanti di un modulo (modulo.json, azioni/) vengono
# letti dal disco ogni volta: se cambiano solo quelli non c'e' niente da rifare. Una riga per modulo: id, tab, nome.
cambiati_tra() {
  "$GIT" -C "$TAKIT_RADICE" diff --name-only "$1" "$2" -- moduli 2>/dev/null | awk -F/ 'NF>3 && $3=="servizi" {print $2}' | sort -u
}
accesi_tra() {
  CAMBIATI="$1" python3 -I - "$TAKIT_IMPIANTO" "$TAKIT_RADICE" <<'FINE_PYTHON' 2>/dev/null
import json, os, sys
impianto, radice = sys.argv[1], sys.argv[2]
try:
    lavoro = json.load(open(impianto, encoding="utf-8"))["lavoro"]
    installati = json.load(open(os.path.join(lavoro, "installati.json"), encoding="utf-8"))
except (OSError, ValueError, KeyError):
    installati = {}
for mid in os.environ.get("CAMBIATI", "").split():
    if isinstance(installati.get(mid), dict) and installati[mid].get("acceso"):
        try:
            nome = json.load(open(os.path.join(radice, "moduli", mid, "modulo.json"), encoding="utf-8"))["nome"]
        except (OSError, ValueError, KeyError):
            nome = mid
        print(mid + "\t" + str(nome).replace("\t", " ").replace("\n", " "))
FINE_PYTHON
}

# (24/11/2026) Dopo l'aggiornamento la console rifa' da sola l'installazione dei moduli cambiati. Per il TAK Server vuol
# dire due-cinque minuti con i telefoni scollegati: chi amministra deve saperlo prima, e scegliere il momento. Si guarda
# adesso, sul repository, che cosa cambiera' (il controllo di ogni mattina puo' averlo visto ore fa, o per una versione
# di prima: di solito si aggiorna appena esce una versione). Se tocca il TAK Server e per questa versione non lo si era
# ancora detto, non si aggiorna: lo si dice, lo si annota, e la volta dopo si procede.
"$GIT" -C "$TAKIT_RADICE" fetch --quiet 2>/dev/null
verso=$("$GIT" -C "$TAKIT_RADICE" rev-parse '@{upstream}' 2>/dev/null) || verso=""
if [ -n "$verso" ] && [ "$verso" != "$prima" ]; then
  if accesi_tra "$(cambiati_tra "$prima" "$verso")" | grep -q "^nucleo-tak$(printf '\t')"; then
    # per quale versione lo si e' gia' detto: accanto agli altri file di lavoro dello stack
    lavoro=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["lavoro"])' "$TAKIT_IMPIANTO" 2>/dev/null)
    [ -n "$lavoro" ] && [ -d "$lavoro" ] || lavoro=$(dirname "$TAKIT_IMPIANTO")
    segno="$lavoro/stack-avvisato.txt"
    # quello che si annota e' come sara' l'installazione del TAK Server (l'impronta della sua cartella "servizi" nella
    # versione nuova): un'altra modifica che non la tocca, uscita nel frattempo, non fa ripetere la domanda
    come=$("$GIT" -C "$TAKIT_RADICE" rev-parse "$verso:moduli/nucleo-tak/servizi" 2>/dev/null) || come=$verso
    if [ "$(cat "$segno" 2>/dev/null)" != "$come" ]; then
      printf '%s\n' "$come" > "$segno" 2>/dev/null
      echo "== In breve"
      echo "! Aggiornamento non ancora eseguito: questa versione cambia l'installazione del TAK Server."
      echo "  Subito dopo l'aggiornamento la console la ripete automaticamente, e il TAK Server puo' riavviarsi: per due-cinque"
      echo "  minuti i telefoni si scollegano, poi si ricollegano automaticamente."
      echo "  Quando nessuno lo sta usando, premere di nuovo \"Aggiorna lo stack all'ultima versione\": partira' subito."
      exit 1
    fi
  fi
fi
# Le righe di aggiorna.sh escono mentre lavora, cosi' la pagina fa vedere a che punto e'; si tengono anche da
# parte, per ripetere in fondo il motivo di un errore. Da un pulsante non c'e' nessuno a cui chiedere nome e
# password: se il repository li vuole, git deve dire subito che non li ha, invece di aspettare (GIT_TERMINAL_PROMPT, sopra).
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
  echo "  Lo stack e' rimasto invariato."
  exit 1
fi
dopo=$("$GIT" -C "$TAKIT_RADICE" rev-parse HEAD 2>/dev/null) || dopo=$prima

# (4/12/2026) A chi amministra si dice il numero di versione ("2.0.1"), non il codice che git da' a ogni modifica
# ("ae50fc8"): il numero sta scritto nella console di quella versione. Il codice resta tra parentesi dove serve a chi
# cura lo stack, e da solo quando il numero non si trova.
numero() {
  "$GIT" -C "$TAKIT_RADICE" show "$1:console/takit_console.py" 2>/dev/null \
    | sed -n 's/^VERSIONE = "\([0-9A-Za-z.+-]\{1,40\}\)"$/\1/p' | head -n 1
}
n_prima=$(numero "$prima"); n_dopo=$(numero "$dopo")

echo
echo "== In breve"
if [ "$prima" = "$dopo" ]; then
  echo "✔ Lo stack era gia' all'ultima versione (${n_dopo:-${dopo:0:7}})."
  exit 0
fi
if [ -z "$n_prima" ] || [ -z "$n_dopo" ]; then
  echo "✔ Stack aggiornato dalla versione ${prima:0:7} alla ${dopo:0:7}."
elif [ "$n_prima" != "$n_dopo" ]; then
  echo "✔ Stack aggiornato dalla versione $n_prima alla $n_dopo."
else
  # modifiche pubblicate senza cambiare numero (documenti, prove, ritocchi): il numero resta, cambia solo il codice
  echo "✔ Stack aggiornato: resta la versione $n_dopo, con le modifiche pubblicate dopo (codice ${dopo:0:7})."
fi
# (12/12/2026) Con un numero nuovo si dice che cosa cambia con le parole di docs/novita.md, scritte per chi amministra;
# senza (documenti, prove) o se le novita' non si leggono, i titoli delle modifiche, come prima.
novita=""
if [ -n "$n_prima" ] && [ -n "$n_dopo" ] && [ "$n_prima" != "$n_dopo" ]; then
  novita=$(python3 -I "$TAKIT_RADICE/strumenti/novita.py" dopo "$n_prima" 2>/dev/null) || novita=""
fi
if [ -n "$novita" ]; then
  echo "Che cosa cambia:"
  printf '%s\n' "$novita" | head -n 40
else
  echo "Che cosa e' cambiato:"
  "$GIT" -C "$TAKIT_RADICE" log --format='  - %s' "$prima..$dopo" 2>/dev/null | head -n 12
fi
da_premere=$(accesi_tra "$(cambiati_tra "$prima" "$dopo")" | cut -f2 | paste -sd, - | sed 's/,/, /g')
if [ -n "$da_premere" ]; then
  echo "Questa versione cambia il modo in cui sono installati: $da_premere."
  echo "  La console ne ripete automaticamente l'installazione, una dopo l'altra, appena riavviata: l'avanzamento e' nel Riepilogo."
  echo "  Un'installazione non riuscita resta in \"Da fare\", con il pulsante per riprovare, e viene inviata un'email."
else
  echo "L'installazione dei moduli non cambia: nessuna altra operazione richiesta."
fi
exit 0
