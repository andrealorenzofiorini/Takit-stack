#!/usr/bin/env python3
"""La parte leggera della prova di versione dell'Hub di ICARO (la lancia prova-versione.sh): legge dal registro del
gestore, senza scaricarle, le tre immagini della versione da provare (pochi KB ciascuna) e verifica:

  - che ci siano tutte e tre, per il tipo di processore di questo server;
  - che dichiarino quella versione (etichetta org.opencontainers.image.version, scritta dal rilascio di ICARO);
  - che non siano diverse da quelle gia' note con lo stesso numero (provate dai manutentori, provate su una copia o
    scaricate qui la prima volta): un'etichetta del registro si puo' spostare, l'impronta di un'immagine no;
  - il patto con lo stack (etichetta org.icaro.patto-stack), se il gestore di ICARO lo scrive: un numero che questo
    modulo non conosce vuol dire che lo stack deve adeguarsi prima.

Lascia anche in $TAKIT_PROVA/novita.txt (dalla 2.12.0 dello stack) le novita' della versione, da far leggere nella
console prima dell'aggiornamento: la data in cui l'immagine e' stata costruita (etichetta
org.opencontainers.image.created) e il testo che il gestore di ICARO scrive nell'etichetta org.icaro.novita
dell'immagine api, se la scrive (un punto per riga). Senza, la console dice che le novita' non ci sono.

Non basta a dire se la versione si avvia come lo stack la avvia: se tutto torna esce con 4 ("da verificare") e lascia
in $TAKIT_PROVA/impronte.txt le impronte lette, per la prova su una copia. Esce con 1 se la versione non e'
compatibile, 3 se il controllo non si e' potuto fare. Il motivo, in una riga, in $TAKIT_PROVA/esito.txt.

Solo libreria standard di Python; il token non compare mai.
"""
import os
import platform
import re
import sys

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.environ.get("TAKIT_RADICE") or os.path.normpath(os.path.join(QUI, "..", "..", ".."))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import registri  # noqa: E402

IMMAGINI = ("api", "worker", "edge")
PATTI_NOTI = {"1"}                       # i patti con lo stack che questo modulo sa avviare
REGISTRO = os.environ.get("TAKIT_HUB_ICARO_REGISTRO") or "ghcr.io/drmauro82"
PROCESSORI = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def esito(codice: int, motivo: str) -> None:
    with open(os.path.join(os.environ["TAKIT_PROVA"], "esito.txt"), "w", encoding="utf-8") as f:
        f.write(motivo + "\n")
    print(("  ✔ " if codice in (0, 4) else "  ! ") + motivo, flush=True)
    sys.exit(codice)


def segreti() -> dict:
    trovati = {}
    try:
        with open(os.environ["TAKIT_SEGRETI"], encoding="utf-8") as f:
            for riga in f:
                nome, uguale, valore = riga.rstrip("\n").partition("=")
                if uguale and nome in ("HUB_ICARO_REGISTRO_UTENTE", "HUB_ICARO_REGISTRO_TOKEN"):
                    trovati[nome] = valore
    except (KeyError, OSError):
        pass
    return trovati


def impronte_in_elenco(percorso: str, versione: str) -> dict:
    """{"api": "sha256:...", ...} dalla riga della versione in un elenco ("0.3.1 api=sha256:... worker=..."); {} se non
    c'e'."""
    try:
        with open(percorso, encoding="utf-8") as f:
            for riga in f:
                parti = riga.split()
                if parti and not riga.startswith("#") and parti[0] == versione:
                    return {k: v for k, _, v in (p.partition("=") for p in parti[1:]) if registri.RE_IMPRONTA.match(v)}
    except OSError:
        pass
    return {}


def novita_della_versione(etichette: dict) -> str:
    """Il testo per $TAKIT_PROVA/novita.txt, dalle etichette dell'immagine api: "" se non dicono niente."""
    righe = []
    fatta = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ]|$)", etichette.get("org.opencontainers.image.created", ""))
    if fatta:
        righe.append(f"data: {int(fatta.group(3))}/{int(fatta.group(2))}/{fatta.group(1)}")
    testo = etichette.get("org.icaro.novita", "").strip()[:8000]
    if testo:
        righe.append(testo)
    return "\n".join(righe)


def main() -> None:
    versione = os.environ.get("TAKIT_VERSIONE_DA_PROVARE", "")
    print(f"== Hub di ICARO {versione}: immagini nel registro", flush=True)
    if not registri.RE_VERSIONE.match(versione):
        esito(3, f"versione non valida ({versione[:40]})")
    s = segreti()
    utente, token = s.get("HUB_ICARO_REGISTRO_UTENTE", ""), s.get("HUB_ICARO_REGISTRO_TOKEN", "")
    if not (utente and token):
        esito(3, "manca l'accesso alle immagini di ICARO: premere \"Accesso alle immagini di ICARO\" nella pagina del modulo")
    macchina = os.environ.get("TAKIT_PROVA_PROCESSORE") or platform.machine().lower()
    processore = PROCESSORI.get(macchina)
    if not processore:
        esito(3, f"tipo di processore non previsto per le immagini di ICARO ({macchina[:20]})")
    cartella = os.path.join(os.environ["TAKIT_DATI"], "hub-icaro")
    note = (("provata dai manutentori dello stack",
             os.environ.get("TAKIT_HUB_ICARO_PROVATE") or os.path.join(QUI, "..", "servizi", "versioni-provate.txt")),
            ("provata su una copia su questo server", os.path.join(cartella, "versioni-compatibili.txt")),
            ("scaricata su questo server la prima volta", os.path.join(cartella, "versioni-viste.txt")))
    gia = [(quando, impronte_in_elenco(percorso, versione)) for quando, percorso in note]
    lette, patto, novita = {}, "", ""
    for nome in IMMAGINI:
        try:
            d = registri.descrizione(f"{REGISTRO}/icaro-hub-{nome}", versione, utente, token, processore)
        except registri.Errore as e:
            esito(3, str(e))
        if d is None:
            esito(3, f"il registro non consente a {utente} di leggere l'immagine {nome}: token scaduto o revocato, oppure "
                     "lettura non concessa dal gestore di ICARO")
        if d.get("assente"):
            esito(1, f"il rilascio {versione} di ICARO è incompleto: nel registro manca l'immagine {nome}")
        if d.get("manca"):
            esito(1, f"l'immagine {nome} della {versione} non esiste per il processore di questo server ({d['manca']})")
        etichette = d["configurazione"]["etichette"]
        scritta = etichette.get("org.opencontainers.image.version", "")
        if scritta != versione:
            esito(1, f"l'immagine {nome} dichiara la versione \"{scritta[:40] or 'nessuna'}\", non la {versione}: "
                     "da segnalare al gestore di ICARO")
        for quando, impronte in gia:
            if impronte.get(nome) and impronte[nome] != d["impronta"]:
                esito(1, f"l'immagine {nome} della {versione} non è quella {quando}: con lo stesso numero di versione ci "
                         "sono immagini diverse. Da segnalare al gestore di ICARO")
        lette[nome] = d["impronta"]
        if nome == "api":
            patto = re.sub(r"[^0-9A-Za-z.-]", "", etichette.get("org.icaro.patto-stack", ""))[:10]
            novita = novita_della_versione(etichette)
        print(f"  ✔ {nome}: versione {versione}, impronta {d['impronta'][7:19]}", flush=True)
    if novita:
        with open(os.path.join(os.environ["TAKIT_PROVA"], "novita.txt"), "w", encoding="utf-8") as f:
            f.write(novita + "\n")
    if patto and patto not in PATTI_NOTI:
        esito(1, f"la {versione} richiede un adeguamento dello stack (patto con lo stack \"{patto}\", non previsto da "
                 "questa versione dello stack)")
    if patto:
        print(f"  ✔ patto con lo stack: {patto}", flush=True)
    with open(os.path.join(os.environ["TAKIT_PROVA"], "impronte.txt"), "w", encoding="utf-8") as f:
        f.write(versione + "".join(f" {n}={lette[n]}" for n in IMMAGINI) + "\n")
    esito(4, "immagini corrette: prima dell'installazione si verificano su una copia dell'Hub")


if __name__ == "__main__":
    main()
