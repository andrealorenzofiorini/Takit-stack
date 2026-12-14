#!/usr/bin/env python3
"""Installa, o porta a un'altra versione, aprs2tak dentro lo stack (modulo APRS).

Scarica aprs2tak.py della versione da installare dalla release su GitHub del progetto, lo controlla e lo lancia con
"installa --takit-stack". Lo lancia il motore (passo "prepara" del modulo), sia per installare sia per passare a una
versione nuova autorizzata dalla console. Si puo' rilanciare: aprs2tak non ripete quello che e' gia' fatto.

I controlli, prima di lanciare qualcosa da amministratore:
- il file deve avere l'impronta scritta nel SHA256SUMS della stessa release (file danneggiato o modificato);
- per le versioni provate con lo stack, l'impronta deve essere quella scritta in versioni-provate.txt (una release
  cambiata dopo la prova non passa); per una versione nuova si annota l'impronta la prima volta e la si pretende
  uguale le volte dopo;
- dentro deve esserci scritta proprio quella versione.

Il file di aprs2tak e' costruito sempre uguale dagli stessi sorgenti: l'impronta di una versione si puo' ricalcolare
dal suo codice (python3 strumenti/costruisci.py nel repository di aprs2tak).

Solo libreria standard di Python.
"""
import hashlib
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

PROGETTO = "andrealorenzofiorini/aprs2tak"
GITHUB = os.environ.get("TAKIT_PROVA_GITHUB", "https://github.com").rstrip("/")   # solo le prove lo cambiano
NOME = "aprs2tak.py"
RE_VERSIONE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")
RE_DOMINIO = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
RE_PERCORSO = re.compile(r"^/[A-Za-z0-9._/-]{1,200}$")
PROGRAMMA_MAX = 8 << 20
QUI = os.path.dirname(os.path.abspath(__file__))


class Errore(Exception):
    pass


def scarica(url: str, massimo: int) -> bytes:
    richiesta = urllib.request.Request(url, headers={"User-Agent": "takit-stack"})
    try:
        with urllib.request.urlopen(richiesta, timeout=60) as r:
            dati = r.read(massimo + 1)
    except urllib.error.HTTPError as e:
        raise Errore(f"GitHub risponde {e.code} per {url.rsplit('/', 1)[-1]}: verificare che la versione esista")
    except (OSError, ValueError) as e:
        raise Errore(f"download da GitHub non riuscito ({type(e).__name__}): verificare che il server raggiunga internet")
    if len(dati) > massimo:
        raise Errore(f"{url.rsplit('/', 1)[-1]} è troppo grande: non è il file di aprs2tak")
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


def impronta_della_release(somme: str) -> str:
    return next((r.split()[0].lower() for r in somme.splitlines()
                 if len(r.split()) == 2 and r.split()[1].lstrip("*") == NOME), "")


def controlla(programma: bytes, versione: str, attesa_release: str, provata: str, vista: str) -> str:
    impronta = hashlib.sha256(programma).hexdigest()
    if attesa_release and impronta != attesa_release:
        raise Errore(f"{NOME} non corrisponde alla release (impronta diversa da SHA256SUMS): file danneggiato o modificato")
    if provata and impronta != provata:
        raise Errore(f"{NOME} {versione} non è quello provato con lo stack (impronta {impronta[:16]}..., attesa "
                     f"{provata[:16]}...): la release è stata modificata. Installazione annullata: va verificata a mano")
    if not provata and vista and impronta != vista:
        raise Errore(f"{NOME} {versione} è diverso da quello scaricato la prima volta: installazione annullata")
    testo = programma.decode("utf-8", errors="replace")
    if f'VERSIONE = "{versione}"' not in testo or f"# aprs2tak {versione} -" not in testo[:300]:
        raise Errore(f"in {NOME} non c'è scritta la versione {versione}: non è il file giusto")
    return impronta


def main() -> int:
    a = {k: os.environ.get(k, "") for k in ("TAKIT_DATI", "TAKIT_DOMINIO", "TAKIT_RADICE", "TAKIT_IMPIANTO",
                                            "APRS_VERSIONE")}
    versione = a["APRS_VERSIONE"]
    if not RE_VERSIONE.match(versione):
        print(f"ERRORE: versione da installare non valida ({versione or 'nessuna'}): questo file lo lancia il motore.")
        return 2
    if not RE_DOMINIO.match(a["TAKIT_DOMINIO"]) or "." not in a["TAKIT_DOMINIO"]:
        print("ERRORE: nell'impianto manca il dominio: senza, la pagina APRS non ha un indirizzo.")
        return 2
    for k in ("TAKIT_DATI", "TAKIT_RADICE", "TAKIT_IMPIANTO"):
        if not RE_PERCORSO.match(a[k]):
            print(f"ERRORE: {k} non è un percorso completo: questo file lo lancia il motore.")
            return 2
    cartella = os.path.join(a["TAKIT_DATI"], "aprs")
    os.makedirs(cartella, mode=0o700, exist_ok=True)
    os.chmod(cartella, 0o700)
    file = os.path.join(cartella, f"aprs2tak-{versione}.py")
    viste = os.path.join(cartella, "versioni-viste.txt")
    provata = impronta_da_elenco(os.path.join(QUI, "versioni-provate.txt"), versione)
    vista = impronta_da_elenco(viste, versione)
    try:
        if os.path.isfile(file):
            with open(file, "rb") as f:
                controlla(f.read(PROGRAMMA_MAX + 1), versione, "", provata, vista)
            print(f"  ✔ aprs2tak {versione}: già scaricato e controllato")
        else:
            print(f"== Download di aprs2tak {versione} dalla sua release su GitHub", flush=True)
            base = f"{GITHUB}/{PROGETTO}/releases/download/v{versione}"
            attesa = impronta_della_release(scarica(f"{base}/SHA256SUMS", 65536).decode("utf-8", "replace"))
            if not re.match(r"^[0-9a-f]{64}$", attesa):
                raise Errore(f"nella release {versione} manca l'impronta di {NOME} (SHA256SUMS)")
            programma = scarica(f"{base}/{NOME}", PROGRAMMA_MAX)
            impronta = controlla(programma, versione, attesa, provata, vista)
            nuovo = file + ".nuovo"
            with open(os.open(nuovo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                f.write(programma)
            os.replace(nuovo, file)
            if provata:
                print(f"  ✔ aprs2tak {versione} scaricato: è quello provato con lo stack")
            else:
                if not vista:
                    with open(os.open(viste, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
                        f.write(f"{versione} {impronta}\n")
                print(f"  ✔ aprs2tak {versione} scaricato e controllato con la sua release (non ancora provato con lo "
                      "stack: la sua impronta è annotata e sarà pretesa uguale le volte successive)")
    except Errore as e:
        print(f"ERRORE: {e}.")
        return 1
    # restano le ultime tre versioni scaricate: tornare indietro non deve per forza passare da GitHub
    scaricati = sorted((os.path.join(cartella, x) for x in os.listdir(cartella)
                        if x.startswith("aprs2tak-") and x.endswith(".py")), key=os.path.getmtime)
    for vecchio in [x for x in scaricati if x != file][:-2]:
        os.unlink(vecchio)
    print(f"== Installazione di aprs2tak {versione}", flush=True)
    ambiente = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                "HOME": os.environ.get("HOME") or "/root"}
    if os.environ.get("APRS2TAK_RADICE_DI_PROVA"):     # solo per le prove: aprs2tak su un server finto
        for k in ("APRS2TAK_RADICE_DI_PROVA", "APRS2TAK_GITHUB_DI_PROVA"):
            if os.environ.get(k):
                ambiente[k] = os.environ[k]
    comando = [sys.executable, "-I", file, "installa", "--takit-stack", "--dominio", a["TAKIT_DOMINIO"],
               "--takit-radice", a["TAKIT_RADICE"], "--takit-impianto", a["TAKIT_IMPIANTO"]]
    try:
        return subprocess.run(comando, env=ambiente, stdin=subprocess.DEVNULL).returncode
    except OSError as e:
        print(f"ERRORE: avvio dell'installazione non riuscito: {e.strerror}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
