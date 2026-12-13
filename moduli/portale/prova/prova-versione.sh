#!/usr/bin/env bash
# Controllo di compatibilita' di una versione nuova di TAK Portal con lo stack (23/11/2026). Leggero: non scarica tutto
# il codice, non costruisce l'immagine, non accende nulla. Dal progetto ufficiale legge soltanto due file della
# versione nuova:
#   - docker-compose.yml, cioe' come si accende. Il file dei servizi dello stack ricalca quello ufficiale: se quello
#     ufficiale e' cambiato, accendere la versione nuova alla vecchia maniera puo' lasciarla a meta'. E' lo stesso
#     controllo che fa servizi/prepara.sh durante un aggiornamento, fatto prima;
#   - package.json, per vedere che sia davvero la versione annunciata.
# Se la versione e' compatibile ne annota il codice: se poi qualcuno sposta quel nome su un altro codice,
# l'aggiornamento se ne accorge e si ferma (prepara.sh confronta con questo).
# Esce con 0 se la versione e' compatibile, 1 se non lo e', 3 se il controllo non si e' potuto fare. Il motivo, in una
# riga, in $TAKIT_PROVA/esito.txt. Lo lancia il motore ("Controlla la compatibilita' della versione nuova").
set -uo pipefail
: "${TAKIT_VERSIONE_DA_PROVARE:?questo file lo lancia il motore}" "${TAKIT_PROVA:?}" "${TAKIT_DATI:?}"
QUI=$(cd "$(dirname "$0")" && pwd)
V=$TAKIT_VERSIONE_DA_PROVARE
PROGETTO=${TAKIT_PORTALE_PROGETTO:-https://github.com/ValleyTacticalSolutions/TAK-Portal.git}
SORGENTE="$TAKIT_DATI/portale/sorgente"
CODICE="$TAKIT_PROVA/codice"
umask 077

esito() {   # codice, motivo
  printf '%s\n' "$2" > "$TAKIT_PROVA/esito.txt"
  if [ "$1" = 0 ]; then echo "  ✔ $2"; else echo "  ! $2"; fi
  exit "$1"
}

echo "== TAK Portal $V: modalità di avvio"
command -v git >/dev/null 2>&1 || esito 3 "su questo server manca git"
# solo l'elenco dei file della versione: i due che servono arrivano quando si leggono, il resto non si scarica
rm -rf "$CODICE"
if ! git -c advice.detachedHead=false clone --quiet --depth 1 --filter=blob:none --no-checkout --branch "$V" \
       "$PROGETTO" "$CODICE" > "$TAKIT_PROVA/scarico.log" 2>&1; then
  esito 3 "impossibile leggere la versione $V di TAK Portal dal progetto ufficiale: forse non è ancora pubblicata"
fi
codice=$(git -C "$CODICE" rev-parse HEAD 2>/dev/null) || codice=""
[ -n "$codice" ] || esito 3 "impossibile leggere il codice della versione $V di TAK Portal"

# Il nome di una versione si puo' spostare; il codice no. Si confronta con quello provato con lo stack o con quello
# annotato la prima volta che questa versione e' stata vista su questo server.
atteso=$(sed -n "s/^$V //p" "$QUI/../servizi/versioni-provate.txt" 2>/dev/null | head -n 1)
[ -n "$atteso" ] || atteso=$(cat "$SORGENTE/$V.commit" 2>/dev/null || true)
if [ -n "$atteso" ] && [ "$atteso" != "$codice" ]; then
  esito 1 "sotto il nome $V di TAK Portal ora c'è un codice diverso (${codice:0:12} invece di ${atteso:0:12}): da verificare manualmente"
fi

if ! git -C "$CODICE" show "HEAD:package.json" > "$TAKIT_PROVA/package.json" 2>> "$TAKIT_PROVA/scarico.log" \
   || ! git -C "$CODICE" show "HEAD:docker-compose.yml" > "$TAKIT_PROVA/docker-compose.yml" 2>> "$TAKIT_PROVA/scarico.log"; then
  # l'elenco dei file c'e' gia' (non serve la rete): se il file non c'e' proprio, non e' un guasto della rete
  if [ -s "$TAKIT_PROVA/package.json" ] && [ -z "$(git -C "$CODICE" ls-tree --name-only HEAD docker-compose.yml 2>/dev/null)" ]; then
    esito 1 "TAK Portal $V non ha più il file di avvio (docker-compose.yml): lo stack non può avviarlo"
  fi
  esito 3 "impossibile leggere i file della versione $V di TAK Portal dal progetto ufficiale"
fi
scritta=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("version", ""))' \
            "$TAKIT_PROVA/package.json" 2>/dev/null) || scritta=""
[ "$scritta" = "$V" ] || esito 1 "il codice pubblicato come TAK Portal $V dichiara la versione \"${scritta:-?}\": non viene installato"

impronta=$(sha256sum "$TAKIT_PROVA/docker-compose.yml" | cut -d' ' -f1)
if ! grep -qx "$impronta" "$QUI/../servizi/servizi-conosciuti.txt"; then
  esito 1 "TAK Portal $V si avvia in un modo diverso da quello previsto dallo stack (il suo file dei servizi è cambiato, docker-compose.yml ${impronta:0:12})"
fi

# compatibile: il codice si annota adesso, ed e' quello che l'aggiornamento dovra' trovare
if [ ! -s "$SORGENTE/$V.commit" ]; then
  mkdir -p "$SORGENTE" && printf '%s\n' "$codice" > "$SORGENTE/$V.commit" \
    || echo "  ! impossibile annotare il codice della versione (verrà annotato dall'aggiornamento)"
fi
esito 0 "TAK Portal $V si avvia come previsto dallo stack (il suo file dei servizi non è cambiato)"
