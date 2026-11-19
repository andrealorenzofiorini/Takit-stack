#!/usr/bin/env python3
"""Installa, o porta a un'altra versione, la rete radio: la parte server di mesh2tak, dentro lo stack.

Scarica rete-meshtastic.sh della versione da installare dalla release su GitHub del progetto mesh2tak, lo controlla e
lo lancia con --takit-stack. Lo lancia il motore (passo "prepara" del modulo), sia per installare sia per passare a
una versione nuova autorizzata dalla console. Si puo' rilanciare: mesh2tak non rifa' quello che e' gia' a posto.

I controlli, prima di lanciare qualcosa da amministratore:
- il file deve avere l'impronta scritta nel SHA256SUMS della stessa release (file rovinato o cambiato per strada);
- per le versioni provate con lo stack, l'impronta deve essere quella scritta in versioni-provate.txt (una release
  cambiata dopo la prova non passa); per una versione nuova si annota l'impronta la prima volta e la si pretende
  uguale le volte dopo;
- dentro deve esserci scritta proprio quella versione.

Dalla 1.22.0 passa a mesh2tak anche dove scrivere l'elenco dei gateway (lo stack pubblica meshtastic-NOME per ognuno)
e il catalogo delle icone di ATAK, lo stesso di infra-TAK, scaricato dal commit scritto in catalogo-icone.txt e usato
solo con quell'impronta: senza, la pagina mostra i nomi delle icone invece delle figure.

Solo libreria standard di Python.
"""
import hashlib
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

PROGETTO = "andrealorenzofiorini/mesh2tak"
GITHUB = os.environ.get("TAKIT_PROVA_GITHUB", "https://github.com").rstrip("/")   # solo le prove lo cambiano
GITHUB_FILE = os.environ.get("TAKIT_PROVA_GITHUB", "https://raw.githubusercontent.com").rstrip("/")
CATALOGO_MAX = 16 << 20
NOME = "rete-meshtastic.sh"
RE_VERSIONE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")
RE_DOMINIO = re.compile(r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
RE_PERCORSO = re.compile(r"^/[A-Za-z0-9._/-]{1,200}$")
SCRIPT_MAX = 16 << 20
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
        raise Errore(f"{url.rsplit('/', 1)[-1]} e' troppo grande: non e' quello di mesh2tak")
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


def prepara_le_icone(cartella: str) -> str:
    """Il catalogo delle icone per la pagina: quello gia' scaricato se ha l'impronta giusta, altrimenti lo scarica.
    Restituisce il percorso, oppure "" (la pagina mostrera' i nomi delle icone): non ferma mai l'installazione."""
    righe = []
    try:
        with open(os.path.join(QUI, "catalogo-icone.txt"), encoding="utf-8") as f:
            righe = [r.split() for r in f if r.strip() and not r.startswith("#")]
    except OSError:
        pass
    if len(righe) != 1 or len(righe[0]) != 2 or not re.match(r"^[0-9a-f]{64}$", righe[0][1]):
        return ""
    indirizzo, attesa = righe[0]
    if GITHUB_FILE != "https://raw.githubusercontent.com":
        indirizzo = indirizzo.replace("https://raw.githubusercontent.com", GITHUB_FILE, 1)
    file = os.path.join(cartella, "icon-catalog.json")
    try:
        with open(file, "rb") as f:
            if hashlib.sha256(f.read(CATALOGO_MAX + 1)).hexdigest() == attesa:
                return file
    except OSError:
        pass
    try:
        dati = scarica(indirizzo, CATALOGO_MAX)
    except Errore as e:
        print(f"! Figure delle icone: {e}. La pagina mostra i nomi delle icone; per riprovare, nella pagina Rete "
              "radio \"Aggiorna l'installazione\".", flush=True)
        return ""
    if hashlib.sha256(dati).hexdigest() != attesa:
        print("! Figure delle icone: il catalogo scaricato non e' quello atteso (impronta diversa). Non lo uso: la "
              "pagina mostra i nomi delle icone.", flush=True)
        return ""
    nuovo = file + ".nuovo"
    with open(os.open(nuovo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
        f.write(dati)
    os.replace(nuovo, file)
    print("  ✔ catalogo delle icone di ATAK scaricato e controllato: la pagina mostra le figure", flush=True)
    return file


def controlla(script: bytes, versione: str, attesa_release: str, provata: str, vista: str) -> str:
    impronta = hashlib.sha256(script).hexdigest()
    if attesa_release and impronta != attesa_release:
        raise Errore(f"{NOME} non e' quello della release (impronta diversa da SHA256SUMS): scaricato male o cambiato")
    if provata and impronta != provata:
        raise Errore(f"{NOME} {versione} non e' quello provato con lo stack (impronta {impronta[:16]}..., attesa "
                     f"{provata[:16]}...): qualcuno ha cambiato la release. Non lo installo: va guardato a mano")
    if not provata and vista and impronta != vista:
        raise Errore(f"{NOME} {versione} e' diverso da quello scaricato la prima volta: non lo installo")
    testo = script.decode("utf-8", errors="replace")
    if f'VERSIONE = "{versione}"' not in testo or f"(mesh2tak {versione})" not in testo[:2000]:
        raise Errore(f"dentro {NOME} non c'e' scritta la versione {versione}: non e' quello giusto")
    return impronta


def main() -> int:
    a = {k: os.environ.get(k, "") for k in ("TAKIT_DATI", "TAKIT_DOMINIO", "TAKIT_RADICE", "TAKIT_IMPIANTO",
                                            "RETE_RADIO_VERSIONE")}
    versione = a["RETE_RADIO_VERSIONE"]
    if not RE_VERSIONE.match(versione):
        print(f"ERRORE: versione da installare non valida ({versione or 'nessuna'}): questo file lo lancia il motore.")
        return 2
    if not RE_DOMINIO.match(a["TAKIT_DOMINIO"]) or "." not in a["TAKIT_DOMINIO"]:
        print("ERRORE: nell'impianto manca il dominio: senza, la pagina della rete non ha un indirizzo.")
        return 2
    for k in ("TAKIT_DATI", "TAKIT_RADICE", "TAKIT_IMPIANTO"):
        if not RE_PERCORSO.match(a[k]):
            print(f"ERRORE: {k} non e' un percorso completo: questo file lo lancia il motore.")
            return 2
    cartella = os.path.join(a["TAKIT_DATI"], "rete-radio")
    os.makedirs(cartella, mode=0o700, exist_ok=True)
    os.chmod(cartella, 0o700)
    file_script = os.path.join(cartella, f"rete-meshtastic-{versione}.sh")
    viste = os.path.join(cartella, "versioni-viste.txt")
    provata = impronta_da_elenco(os.path.join(QUI, "versioni-provate.txt"), versione)
    vista = impronta_da_elenco(viste, versione)
    try:
        if os.path.isfile(file_script):
            with open(file_script, "rb") as f:
                controlla(f.read(SCRIPT_MAX + 1), versione, "", provata, vista)
            print(f"  ✔ mesh2tak {versione}: gia' scaricato e controllato")
        else:
            print(f"== Scarico mesh2tak {versione} dalla sua release su GitHub", flush=True)
            somme = scarica(f"{GITHUB}/{PROGETTO}/releases/download/v{versione}/SHA256SUMS", 65536).decode("utf-8", "replace")
            attesa = next((r.split()[0].lower() for r in somme.splitlines()
                           if len(r.split()) == 2 and r.split()[1].lstrip("*") == NOME), "")
            if not re.match(r"^[0-9a-f]{64}$", attesa):
                raise Errore(f"nella release {versione} manca l'impronta di {NOME} (SHA256SUMS)")
            script = scarica(f"{GITHUB}/{PROGETTO}/releases/download/v{versione}/{NOME}", SCRIPT_MAX)
            impronta = controlla(script, versione, attesa, provata, vista)
            nuovo = file_script + ".nuovo"
            with open(os.open(nuovo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
                f.write(script)
            os.replace(nuovo, file_script)
            if provata:
                print(f"  ✔ mesh2tak {versione} scaricato: e' quello provato con lo stack")
            else:
                if not vista:
                    with open(os.open(viste, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
                        f.write(f"{versione} {impronta}\n")
                print(f"  ✔ mesh2tak {versione} scaricato e controllato con la sua release (non ancora provato con lo stack: "
                      "la sua impronta e' annotata e sara' pretesa uguale le volte dopo)")
    except Errore as e:
        print(f"ERRORE: {e}.")
        return 1
    # restano le ultime tre versioni scaricate: tornare indietro non deve per forza passare da GitHub
    scaricati = sorted((os.path.join(cartella, x) for x in os.listdir(cartella)
                        if x.startswith("rete-meshtastic-") and x.endswith(".sh")), key=os.path.getmtime)
    for vecchio in [x for x in scaricati if x != file_script][:-2]:
        os.unlink(vecchio)
    print(f"== Installo la rete radio (mesh2tak {versione})", flush=True)
    ambiente = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                "HOME": os.environ.get("HOME") or "/root"}
    if os.environ.get("RETE_PROVA_RADICE"):           # solo per le prove: mesh2tak su un server finto, con programmi finti
        for k in ("RETE_PROVA_RADICE", "RETE_PROVA_AUTHENTIK", "PATH"):
            if os.environ.get(k):
                ambiente[k] = os.environ[k]
    comando = ["bash", file_script, "installa", "--takit-stack", "--dominio", a["TAKIT_DOMINIO"],
               "--takit-radice", a["TAKIT_RADICE"], "--takit-impianto", a["TAKIT_IMPIANTO"]]
    if tuple(int(x) for x in versione.split(".")) >= (1, 22, 0):
        # dalla 1.22.0 mesh2tak scrive qui l'elenco dei gateway: lo stack pubblica meshtastic-NOME per ognuno
        comando += ["--takit-pagine", os.path.join(cartella, "pagine.json")]
        icone = prepara_le_icone(cartella)
        if icone:
            comando += ["--takit-icone", icone]
    try:
        return subprocess.run(comando, env=ambiente, stdin=subprocess.DEVNULL).returncode
    except OSError as e:
        print(f"ERRORE: non riesco a lanciare l'installazione: {e.strerror}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
