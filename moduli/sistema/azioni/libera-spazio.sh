#!/usr/bin/env bash
# Libera spazio sul disco del server togliendo solo quello che si puo' rifare: gli avanzi delle costruzioni
# delle immagini (ogni aggiornamento di TAK Portal e ogni installazione del TAK Server ne lasciano), le immagini
# rimaste senza nome, il diario del sistema oltre i 500 MB, i pacchetti scaricati dagli aggiornamenti del
# sistema. NON tocca: contenitori, dati dei moduli, database, certificati, backup, immagini in uso.
# Lo preme l'amministratore; lo stack lo preme da solo, al massimo una volta al giorno, quando il disco passa
# l'80 per cento.
#
# Che cosa togliere e a che soglia: dal "Guard Dog" di infra-TAK 10.4.1-alpha
# (scripts/guarddog/tak-buildcache-reclaim.sh; Copyright (C) 2026 Andreas Johansson, TAKWERX; AGPL-3.0-or-later),
# riscritto il 19/11/2026. Diverso da li': le immagini con un nome non si tolgono mai, nemmeno se nessun
# contenitore le usa (potrebbero essere quelle di un modulo spento apposta).
set -uo pipefail
D=${TAKIT_DOCKER:-docker}
DOVE=${TAKIT_DISCO:-/}
pieno() { df --output=pcent "$DOVE" 2>/dev/null | tail -n 1 | tr -dc 0-9; }
liberi() { df --output=avail -B1 "$DOVE" 2>/dev/null | tail -n 1 | tr -dc 0-9; }
prima=$(liberi); pc=$(pieno)
echo "== Spazio sul disco"
echo "  prima: pieno al ${pc:-?}%"
if [ "${pc:-0}" -ge 80 ]; then
  echo "  rimozione di tutti i residui della costruzione delle immagini..."
  "$D" builder prune -af >/dev/null 2>&1 || echo "  (Docker non ha rimosso i residui della costruzione delle immagini)"
else
  echo "  rimozione dei residui della costruzione piu' vecchi di sette giorni..."
  "$D" builder prune -af --filter until=168h >/dev/null 2>&1 || echo "  (Docker non ha rimosso i residui della costruzione delle immagini)"
fi
echo "  rimozione delle immagini rimaste senza nome..."
"$D" image prune -f >/dev/null 2>&1 || true
if command -v journalctl >/dev/null 2>&1; then
  echo "  accorcio il diario del sistema a 500 MB..."
  journalctl --vacuum-size=500M >/dev/null 2>&1 || true
fi
if command -v apt-get >/dev/null 2>&1; then
  echo "  rimozione dei pacchetti gia' installati dagli aggiornamenti del sistema..."
  apt-get clean >/dev/null 2>&1 || true
fi
dopo=$(liberi); pc=$(pieno)
echo
echo "== In breve"
mb=$(( ( ${dopo:-0} - ${prima:-0} ) / 1048576 )); [ "$mb" -lt 0 ] && mb=0
if [ "$mb" -ge 1024 ]; then echo "✔ Liberati circa $(( mb / 1024 )) GB. Il disco e' pieno al ${pc:-?}%."
else echo "✔ Liberati circa $mb MB. Il disco e' pieno al ${pc:-?}%."
fi
if [ "${pc:-0}" -ge 90 ]; then
  echo "ERRORE: il disco e' ancora pieno al ${pc}%. Lo spazio occupato e' di dati effettivi: registri e database dei moduli, backup."
  echo "  Preparare un rapporto per l'assistenza e inviarlo ai manutentori dello stack, oppure ampliare il disco."
  exit 1
fi
[ "${pc:-0}" -ge 80 ] && echo "  Resta sopra l'80%: lo spazio occupato e' di dati effettivi. Da verificare con i manutentori dello stack."
exit 0
