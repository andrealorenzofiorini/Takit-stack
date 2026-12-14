#!/usr/bin/env bash
# Ripristina organizzazioni, elenchi e certificati APRS da un backup. Lo lancia il ripristino dei backup con il modulo
# fermo; dopo, il ripristino lo reinstalla e l'installazione rende i file leggibili dal servizio di aprs2tak.
# Se non riesce, i dati di prima restano com'erano.
set -uo pipefail
: "${TAKIT_COPIA_CARTELLA:?questo file lo lancia il ripristino dei backup}"
R=${TAKIT_PROVA_RADICE:-}          # solo per le prove: un server finto dentro una cartella
ARCHIVIO="$TAKIT_COPIA_CARTELLA/aprs.tar"
[ -s "$ARCHIVIO" ] || { echo "ERRORE: Ripristino di APRS non riuscito: nel backup manca aprs.tar."; exit 1; }
exec python3 -I - "$ARCHIVIO" "${R:-}" <<'FINE_PY'
import os
import shutil
import sys
import tarfile
import tempfile

archivio, radice = sys.argv[1], sys.argv[2]
DATI = radice + "/var/lib/aprs2tak"
AMMESSI = ("impostazioni.json", "certificati", "avvisi.json")


def fine(testo: str) -> None:
    print("ERRORE: Ripristino di APRS non riuscito: " + testo)
    sys.exit(1)


def parti(nome: str) -> list:
    return [p for p in nome.split("/") if p not in ("", ".")]


try:
    with tarfile.open(archivio, "r:") as t:
        membri = t.getmembers()
        for m in membri:
            pezzi = parti(m.name)
            if m.name.startswith("/") or ".." in pezzi or not (m.isfile() or m.isdir()):
                fine(f"aprs.tar contiene un file inatteso ({m.name[:80]}): nessuna modifica.")
            if pezzi[:3] != ["var", "lib", "aprs2tak"]:
                if m.isdir() and pezzi == ["var", "lib", "aprs2tak"][:len(pezzi)]:
                    continue                    # le cartelle che contengono i dati
                fine(f"aprs.tar contiene un file inatteso ({m.name[:80]}): nessuna modifica.")
            if len(pezzi) > 3 and pezzi[3] not in AMMESSI:
                fine(f"aprs.tar contiene un file inatteso ({m.name[:80]}): nessuna modifica.")
        os.makedirs(DATI, mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DATI, prefix=".ripristino-") as tmp:
            for m in membri:
                pezzi = parti(m.name)[3:]
                if not pezzi:
                    continue
                destinazione = os.path.join(tmp, *pezzi)
                if m.isdir():
                    os.makedirs(destinazione, mode=0o700, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(destinazione), mode=0o700, exist_ok=True)
                sorgente = t.extractfile(m)
                if sorgente is not None:
                    with open(os.open(destinazione, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                        shutil.copyfileobj(sorgente, f)
            if not os.path.isfile(os.path.join(tmp, "impostazioni.json")):
                fine("in aprs.tar mancano le impostazioni: nessuna modifica.")
            # i dati di prima si spostano accanto e tornano al loro posto se lo scambio non riesce
            spostati = []
            try:
                for nome in AMMESSI:
                    nuovo, vecchio = os.path.join(tmp, nome), os.path.join(DATI, nome)
                    if not os.path.exists(nuovo):
                        continue
                    if os.path.lexists(vecchio):
                        os.rename(vecchio, os.path.join(tmp, ".prima-" + nome))
                        spostati.append(nome)
                    os.rename(nuovo, vecchio)
            except OSError:
                for nome in spostati:
                    vecchio = os.path.join(DATI, nome)
                    if os.path.isdir(vecchio) and not os.path.islink(vecchio):
                        shutil.rmtree(vecchio)
                    elif os.path.lexists(vecchio):
                        os.unlink(vecchio)
                    os.rename(os.path.join(tmp, ".prima-" + nome), vecchio)
                raise
except (tarfile.TarError, OSError) as e:
    fine(f"aprs.tar non si apre ({type(e).__name__}): nessuna modifica.")
certificati = os.path.join(DATI, "certificati")
quanti = len([x for x in os.listdir(certificati) if os.path.isdir(os.path.join(certificati, x))]) if os.path.isdir(certificati) else 0
print(f"✔ organizzazioni e certificati APRS ripristinati ({quanti} certificati)")
FINE_PY
