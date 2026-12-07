#!/usr/bin/env python3
"""Scarica e controlla il programma della Revisione degli interventi dalla sua release su GitHub.

Il programma vive in un repository suo (andrealorenzofiorini/After-action-review-): qui nello stack c'e' solo
l'installazione. Questo file scarica il pacchetto della versione da installare (takit-revisione.tar.gz), lo controlla
e lo apre in <dati>/revisione/scaricate/<versione>/. Lo lancia servizi/prepara.sh; la prova di compatibilita'
(prova/prova-versione.sh) usa le stesse funzioni.

I controlli, prima di usare qualcosa:
- il pacchetto deve avere l'impronta scritta nel SHA256SUMS della stessa release (rovinato o cambiato per strada);
- per le versioni scritte in versioni-provate.txt l'impronta deve essere quella (una release cambiata dopo non passa);
  per una versione nuova l'impronta si annota la prima volta (<dati>/revisione/versioni-viste.txt) e si pretende
  uguale le volte dopo;
- dentro ci devono essere solo i file previsti, file normali, con nomi semplici: il pacchetto non si "estrae", si
  leggono i file uno per uno e si riscrivono qui;
- VERSIONE deve dire proprio quella versione, e FORMATO deve essere un patto che questo stack conosce.

Attenzione a che cosa vuol dire: utente.sql del pacchetto viene eseguito nel database del TAK Server da
amministratore del database. Installare una versione vuol dire fidarsi di chi l'ha scritta: per questo le impronte.

Solo libreria standard di Python.
"""
import hashlib
import io
import os
import re
import shutil
import sys
import tarfile
import urllib.error
import urllib.request

PROGETTO = "andrealorenzofiorini/After-action-review-"
GITHUB = os.environ.get("TAKIT_PROVA_GITHUB", "https://github.com").rstrip("/")   # solo le prove lo cambiano
NOME = "takit-revisione.tar.gz"
PACCHETTO_MAX = 8 << 20
FILE_MAX = 2 << 20
FORMATI = ("1",)                 # i patti con il pacchetto che questo stack sa rispettare
SERVONO = ("app/revisione.py", "app/pg.py", "app/pagina.html", "app/pagina.css", "app/pagina.js", "utente.sql",
           "VERSIONE", "FORMATO")
RE_VERSIONE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")
RE_FILE = re.compile(r"^(FORMATO|LICENSE|VERSIONE|utente\.sql|app/[A-Za-z0-9][A-Za-z0-9._-]{0,60})$")
QUI = os.path.dirname(os.path.abspath(__file__))


class Errore(Exception):
    pass


def scarica(url: str, massimo: int) -> bytes:
    richiesta = urllib.request.Request(url, headers={"User-Agent": "takit-stack"})
    try:
        with urllib.request.urlopen(richiesta, timeout=60) as r:
            dati = r.read(massimo + 1)
    except urllib.error.HTTPError as e:
        raise Errore(f"GitHub risponde {e.code} per {url.rsplit('/', 1)[-1]}: la versione esiste?")
    except (OSError, ValueError) as e:
        raise Errore(f"non riesco a scaricare da GitHub ({type(e).__name__}): il server raggiunge internet?")
    if len(dati) > massimo:
        raise Errore(f"{url.rsplit('/', 1)[-1]} e' troppo grande: non e' quello della revisione")
    return dati


def impronta_da_elenco(percorso: str, versione: str) -> str:
    """La riga "VERSIONE IMPRONTA" di un elenco (righe con # ignorate), oppure ""."""
    try:
        with open(percorso, encoding="utf-8") as f:
            for riga in f:
                pezzi = riga.split()
                if len(pezzi) == 2 and not riga.startswith("#") and pezzi[0] == versione:
                    return pezzi[1].lower()
    except OSError:
        pass
    return ""


def dalla_release(versione: str):
    """Scarica SHA256SUMS e pacchetto della versione. Restituisce (pacchetto, impronta scritta nella release)."""
    indirizzo = f"{GITHUB}/{PROGETTO}/releases/download/v{versione}"
    somme = scarica(f"{indirizzo}/SHA256SUMS", 65536).decode("utf-8", "replace")
    attesa = next((r.split()[0].lower() for r in somme.splitlines()
                   if len(r.split()) == 2 and r.split()[1].lstrip("*") == NOME), "")
    if not re.match(r"^[0-9a-f]{64}$", attesa):
        raise Errore(f"nella release {versione} manca l'impronta di {NOME} (SHA256SUMS)")
    return scarica(f"{indirizzo}/{NOME}", PACCHETTO_MAX), attesa


def leggi_il_pacchetto(dati: bytes, versione: str) -> dict:
    """{nome: contenuto} dei file del pacchetto, dopo aver controllato che dentro ci sia solo quello che ci deve essere."""
    file = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(dati), mode="r:gz") as t:
            for n, m in enumerate(t):
                if n > 60:
                    raise Errore("nel pacchetto ci sono troppi file")
                if m.isdir() and m.name in ("app", "app/", "."):
                    continue
                if not m.isfile() or not RE_FILE.match(m.name) or m.name in file:
                    raise Errore(f"nel pacchetto c'e' qualcosa di non previsto ({m.name[:80]!r})")
                if m.size > FILE_MAX:
                    raise Errore(f"nel pacchetto {m.name} e' troppo grande")
                file[m.name] = t.extractfile(m).read(FILE_MAX + 1)
    except (tarfile.TarError, EOFError, OSError) as e:
        raise Errore(f"il pacchetto non si apre ({type(e).__name__}): non e' quello della revisione")
    mancano = [n for n in SERVONO if n not in file]
    if mancano:
        raise Errore(f"nel pacchetto manca {', '.join(mancano)}")
    if file["VERSIONE"].decode("utf-8", "replace").strip() != versione:
        raise Errore(f"dentro il pacchetto non c'e' scritta la versione {versione}: non e' quello giusto")
    formato = file["FORMATO"].decode("utf-8", "replace").strip()
    if formato not in FORMATI:
        raise Errore(f"questa versione della revisione vuole uno stack piu' nuovo (patto {formato[:10]!r}, questo stack "
                     f"conosce {', '.join(FORMATI)}): prima va aggiornato lo stack")
    if b"@PASSWORD@" not in file["utente.sql"]:
        raise Errore("utente.sql del pacchetto non e' fatto come lo stack si aspetta")
    return file


def controlla(dati: bytes, versione: str, attesa_release: str, provata: str, vista: str) -> str:
    """Le impronte. Restituisce quella del pacchetto, o si ferma dicendo perche'."""
    impronta = hashlib.sha256(dati).hexdigest()
    if attesa_release and impronta != attesa_release:
        raise Errore(f"{NOME} non e' quello della release (impronta diversa da SHA256SUMS): scaricato male o cambiato")
    if provata and impronta != provata:
        raise Errore(f"la revisione {versione} non e' quella provata con lo stack (impronta {impronta[:16]}..., attesa "
                     f"{provata[:16]}...): qualcuno ha cambiato la release. Non la installo: va guardata a mano")
    if not provata and vista and impronta != vista:
        raise Errore(f"la revisione {versione} e' diversa da quella scaricata la prima volta: non la installo")
    return impronta


def annota(viste: str, versione: str, impronta: str) -> None:
    os.makedirs(os.path.dirname(viste), exist_ok=True)
    with open(os.open(viste, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
        f.write(f"{versione} {impronta}\n")


def main() -> int:
    dati_stack, versione = os.environ.get("TAKIT_DATI", ""), os.environ.get("REVISIONE_VERSIONE", "")
    if not RE_VERSIONE.match(versione):
        print(f"ERRORE: versione da installare non valida ({versione or 'nessuna'}): questo file lo lancia il motore.")
        return 2
    if not dati_stack.startswith("/"):
        print("ERRORE: TAKIT_DATI non e' un percorso completo: questo file lo lancia il motore.")
        return 2
    cartella = os.path.join(dati_stack, "revisione")
    arrivo = os.path.join(cartella, "scaricate", versione)
    viste = os.path.join(cartella, "versioni-viste.txt")
    provata = impronta_da_elenco(os.path.join(QUI, "versioni-provate.txt"), versione)
    vista = impronta_da_elenco(viste, versione)
    try:
        segno = os.path.join(arrivo, ".impronta")
        if os.path.isfile(segno) and os.path.isfile(os.path.join(arrivo, "app", "revisione.py")):
            with open(segno, encoding="utf-8") as f:
                gia = f.read().strip()
            if gia and gia == (provata or vista):
                print(f"  ✔ revisione {versione}: gia' scaricata e controllata")
                return 0
        print(f"== Scarico la revisione {versione} dalla sua release su GitHub", flush=True)
        pacchetto, attesa = dalla_release(versione)
        impronta = controlla(pacchetto, versione, attesa, provata, vista)
        file = leggi_il_pacchetto(pacchetto, versione)
        nuovo = arrivo + ".nuovo"
        shutil.rmtree(nuovo, ignore_errors=True)
        os.makedirs(os.path.join(nuovo, "app"), mode=0o755)
        for nome, contenuto in file.items():
            with open(os.open(os.path.join(nuovo, nome), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644), "wb") as f:
                f.write(contenuto)
        with open(os.path.join(nuovo, ".impronta"), "w", encoding="utf-8") as f:
            f.write(impronta + "\n")
        shutil.rmtree(arrivo, ignore_errors=True)
        os.replace(nuovo, arrivo)
        if provata:
            print(f"  ✔ revisione {versione} scaricata: e' quella provata con lo stack")
        else:
            if not vista:
                annota(viste, versione, impronta)
            print(f"  ✔ revisione {versione} scaricata e controllata con la sua release (la sua impronta e' annotata e "
                  "sara' pretesa uguale le volte dopo)")
    except Errore as e:
        print(f"ERRORE: {e}.")
        return 1
    except OSError as e:
        print(f"ERRORE: non riesco a scrivere il programma della revisione in {cartella} ({e}).")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
