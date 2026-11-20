#!/usr/bin/env python3
"""Il pacchetto di TAK Server scaricato da tak.gov: aprirlo, leggerne la versione, e i rimedi noti quando la
costruzione delle sue immagini non riesce. Lo usano servizi/prepara.sh (installazione) e azioni/pacchetto.py
(aggiornamento a un pacchetto nuovo).

Uso:
  pacchetto_tak.py apri ZIP CARTELLA          apre il pacchetto in CARTELLA (che non deve esistere)
  pacchetto_tak.py versione ZIP|CARTELLA      la versione: da tak/version.txt, altrimenti dal nome
  pacchetto_tak.py rimedi REGISTRO FILE...    se il registro di una costruzione non riuscita mostra un guaio noto,
                                              corregge i file di costruzione, dice che cosa ha fatto ed esce con 0;
                                              altrimenti esce con 1 e non tocca niente

I rimedi della costruzione vengono da infra-TAK (https://github.com/takwerx/infra-TAK), file app.py, funzioni
_patch_tak_hardened_dockerfile e _patch_tak_db_pgdg_releasever, versione 10.4.1-alpha. Copyright (C) 2026 Andreas
Johansson (TAKWERX). Licenza AGPL-3.0-or-later. Adattati per takit-stack il 20/11/2026: da li' vengono i due guai e
le due correzioni (le regole di sostituzione sono le loro). Qui sono diversi il quando e il come: infra-TAK corregge i
file prima di ogni costruzione; qui i file del pacchetto restano come li pubblica tak.gov, e si correggono solo dopo
una costruzione non riuscita il cui registro mostra proprio quel guaio, per riprovarla una volta.
Solo libreria standard di Python.
"""
import os
import re
import sys
import zipfile
from typing import List, Optional, Tuple

PEZZO = 1 << 20
# La versione come la scrive il TAK Server (tak/version.txt, nome del pacchetto): 5.8-RELEASE-103
RE_VERSIONE = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?-([A-Za-z]+)-?(\d+)")
# L'ordine dei tipi di uscita, a parita' di numero: una RELEASE viene dopo le prove
TIPI = {"DEV": 0, "SNAPSHOT": 0, "ALPHA": 1, "BETA": 2, "RC": 3, "RELEASE": 4}


def _cima(nomi: List[str]) -> int:
    """Quanti caratteri togliere ai nomi: di solito tutto il pacchetto sta in una cartella sola."""
    cima = {n.split("/")[0] for n in nomi if n}
    return len(cima.pop()) + 1 if len(cima) == 1 and any("/" in n for n in nomi) else 0


def apri(sorgente: str, destinazione: str) -> None:
    """Apre il pacchetto in una cartella nuova. Un percorso che esce dalla cartella ferma tutto."""
    with zipfile.ZipFile(sorgente) as z:
        taglio = _cima(z.namelist())
        radice = os.path.realpath(destinazione)
        os.makedirs(radice)
        for voce in z.infolist():
            dentro = voce.filename[taglio:]
            if not dentro:
                continue
            arrivo = os.path.realpath(os.path.join(radice, dentro))
            if not arrivo.startswith(radice + os.sep):
                raise ValueError("il pacchetto contiene un percorso che esce dalla sua cartella")
            if voce.is_dir():
                os.makedirs(arrivo, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(arrivo), exist_ok=True)
            with z.open(voce) as da, open(arrivo, "wb") as a:
                while True:
                    pezzo = da.read(PEZZO)
                    if not pezzo:
                        break
                    a.write(pezzo)


def grandezza_aperto(sorgente: str) -> int:
    """Quanto occupa il pacchetto una volta aperto."""
    with zipfile.ZipFile(sorgente) as z:
        return sum(v.file_size for v in z.infolist())


def _dal_nome(nome: str) -> str:
    m = RE_VERSIONE.search(os.path.basename(nome))
    return m.group(0) if m else ""


def versione_del_pacchetto(sorgente: str) -> str:
    """La versione scritta dentro il pacchetto (tak/version.txt), altrimenti quella del nome del file."""
    try:
        with zipfile.ZipFile(sorgente) as z:
            nomi = z.namelist()
            taglio = _cima(nomi)
            for n in nomi:
                if n[taglio:] == "tak/version.txt":
                    testo = z.read(n)[:200].decode("utf-8", "replace")
                    m = RE_VERSIONE.search(testo)
                    if m:
                        return m.group(0)
    except (OSError, zipfile.BadZipFile):
        pass
    return _dal_nome(sorgente)


def versione_aperta(cartella: str) -> str:
    """La versione del pacchetto aperto in una cartella (tak/version.txt, altrimenti il nome scritto in .pacchetto)."""
    for file in (os.path.join(cartella, "tak", "version.txt"), os.path.join(cartella, ".pacchetto")):
        try:
            with open(file, encoding="utf-8", errors="replace") as f:
                m = RE_VERSIONE.search(f.read(200))
            if m:
                return m.group(0)
        except OSError:
            continue
    return ""


def chiave(versione: str) -> Optional[Tuple[int, int, int, int, int]]:
    """Per confrontare due versioni: 5.8-RELEASE-103 viene dopo 5.8-RELEASE-75 e prima di 5.9-RELEASE-1."""
    m = RE_VERSIONE.search(versione or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), TIPI.get(m.group(4).upper(), 0), int(m.group(5)))


def stessa_versione(una: str, altra: str) -> bool:
    """Due scritture della stessa versione ("TAK Server 5.8-RELEASE-103" e "5.8-RELEASE-103-HEAD" lo sono)."""
    a, b = chiave(una), chiave(altra)
    return a is not None and a == b


# --------------------------------------------------------------------------------------------------------------------
# I rimedi della costruzione (da infra-TAK, vedi in cima)

SEGNO_PGDG = "# takit-stack: archivi di PostgreSQL sul percorso della versione principale di RHEL"
PASSO_PGDG = (SEGNO_PGDG + "\n"
              "RUN for f in /etc/yum.repos.d/pgdg*.repo; do [ -f \"$f\" ] && "
              "sed -i 's|/rhel-\\$releasever[_a-z.$]*-\\$basearch|/rhel-'\"$(rpm -E %rhel)\"'-$basearch|g' \"$f\"; "
              "done; true\n")


def _senza_best(testo: str) -> str:
    """Guaio 1 (infra-TAK, 14/10/2026): il file del TAK Server tiene ferma la versione di OpenSSL dell'immagine di base
    mentre aggiorna il resto; quando Red Hat pubblica un curl che vuole un OpenSSL piu' nuovo, "microdnf update" rifiuta
    tutto e la costruzione si ferma. Con --nobest l'aggiornamento lascia curl dov'e' finche' non ce n'e' uno adatto, e
    OpenSSL resta quello voluto dal TAK Server."""
    return re.sub(r"(?m)^(RUN\s+microdnf\s+update\s+-y)(?![^\n]*--nobest)", r"\1 --nobest", testo)


def _pgdg_sulla_principale(testo: str) -> str:
    """Guaio 2 (infra-TAK, 12/11/2026): il file del database aggiorna l'immagine all'ultima versione minore di RHEL, e gli
    archivi di PostgreSQL (PGDG) la cercano in una cartella che PGDG pubblica solo qualche tempo dopo: ogni archivio
    risponde 404 e la costruzione si ferma. La cartella della versione principale ha gli stessi pacchetti. Si aggiunge un
    passo dopo ogni RUN che installa l'archivio di PGDG; si toccano solo i file pgdg*.repo."""
    if SEGNO_PGDG in testo:
        return testo
    righe, uscita, i = testo.splitlines(keepends=True), [], 0
    while i < len(righe):
        if not re.match(r"(?i)\s*RUN\s", righe[i]):
            uscita.append(righe[i])
            i += 1
            continue
        j = i
        while righe[j].rstrip("\r\n").rstrip().endswith("\\") and j + 1 < len(righe):
            j += 1
        blocco = righe[i:j + 1]
        uscita.extend(blocco)
        if re.search(r"pgdg-redhat-repo[^\s'\"]*\.rpm", "".join(blocco)):
            if not uscita[-1].endswith("\n"):
                uscita[-1] += "\n"
            uscita.append(PASSO_PGDG)
        i = j + 1
    return "".join(uscita)


RIMEDI = (
    (re.compile(r"cannot install the best update candidate|Could not depsolve transaction", re.I), _senza_best,
     "\"microdnf update --nobest\": l'aggiornamento non si ferma su un curl che vuole un OpenSSL piu' nuovo di quello "
     "voluto dal TAK Server"),
    (re.compile(r"pgdg[^\n]*(404|Cannot download|Failed to download|Status code)|"
                r"(404|Cannot download|Failed to download)[^\n]*pgdg|downloading metadata for repository '?pgdg", re.I),
     _pgdg_sulla_principale,
     "archivi di PostgreSQL sulla versione principale di RHEL: PGDG non ha ancora la cartella della versione minore "
     "piu' nuova"),
)


def rimedi(registro: str, file_di_costruzione: List[str]) -> List[str]:
    """Corregge i file di costruzione se il registro mostra un guaio noto. Restituisce che cosa ha corretto."""
    try:
        with open(registro, encoding="utf-8", errors="replace") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - (256 << 10)))     # il motivo sta in fondo
            coda = f.read()
    except OSError:
        return []
    fatti = []
    for segno, correggi, detto in RIMEDI:
        if not segno.search(coda):
            continue
        cambiati = []
        for file in file_di_costruzione:
            try:
                with open(file, encoding="utf-8") as f:
                    prima = f.read()
            except OSError:
                continue
            dopo = correggi(prima)
            if dopo != prima:
                with open(file, "w", encoding="utf-8") as f:
                    f.write(dopo)
                cambiati.append(os.path.basename(file))
        if cambiati:
            fatti.append(f"{', '.join(cambiati)}: {detto}")
    return fatti


def main(argomenti: List[str]) -> int:
    if len(argomenti) == 3 and argomenti[0] == "apri":
        try:
            apri(argomenti[1], argomenti[2])
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            print(f"ERRORE: non riesco ad aprire il pacchetto: {str(e)[:200]}")
            return 1
        return 0
    if len(argomenti) == 2 and argomenti[0] == "versione":
        v = versione_aperta(argomenti[1]) if os.path.isdir(argomenti[1]) else versione_del_pacchetto(argomenti[1])
        print(v)
        return 0 if v else 1
    if len(argomenti) >= 3 and argomenti[0] == "rimedi":
        fatti = rimedi(argomenti[1], argomenti[2:])
        for x in fatti:
            print(f"  corretto {x}")
        return 0 if fatti else 1
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
