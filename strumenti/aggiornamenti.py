#!/usr/bin/env python3
"""Aggiornamenti dei moduli: controlla se c'e' una versione nuova di ogni modulo e avvisa. Non installa nulla.

Per ogni modulo la scheda dice (voce "versione", formato 3) quale versione e' stata provata con questo stack
e dove guardare se ne e' uscita una nuova: i rilasci di un progetto su GitHub o, dal formato 18, le etichette di
un'immagine in un registro privato, con l'accesso di sola lettura che il modulo tiene tra i suoi segreti. Installare la versione
nuova resta una scelta dell'amministratore, con un pulsante nella console: un aggiornamento che parte da solo
durante un intervento puo' lasciare senza server.

Uso
  aggiornamenti.py controlla --impianto FILE    guarda le versioni nuove e, se ne trova, manda un'email

Solo libreria standard di Python.
"""
import argparse
import calendar
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

import misure
import novita
import posta
import registri
from impianto import (Impianto, almeno, carica_stack, e_installato, impronte_dei_servizi, indirizzo_della_console,
                      leggi_impianto, leggi_installati, leggi_json, leggi_segreti, moduli_in_uso, scrivi_json)

FILE = ("aggiornamenti.json",)
VERSIONI = ("versioni.json",)
# (23/11/2026) l'esito dell'ultima prova di compatibilita' di ogni modulo: {modulo: {versione, esito, perche, quando, impronta}}
COMPATIBILITA = ("compatibilita.json",)
# (2.12.0) le novita' di una versione nuova che un modulo ha letto da se' durante il controllo di compatibilita' (dove il
# suo programma le pubblica: per l'Hub di ICARO, nelle immagini): {modulo: {versione, voci}}. Quelle dei programmi con i
# rilasci su GitHub stanno invece in aggiornamenti.json, accanto alla versione trovata.
NOVITA_DEI_MODULI = ("novita-dei-moduli.json",)
ESITI = ("compatibile", "non-compatibile", "da-verificare", "da-provare")
QUI = os.path.dirname(os.path.abspath(__file__))
# secondi, solo per sicurezza: il motore ferma da se' il controllo di un modulo dopo i minuti della sua scheda (pochi:
# il pulsante "Controlla gli aggiornamenti" ha 15 minuti per tutto)
CONTROLLO_MASSIMO = 11 * 60
RE_VERSIONE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,40}$")
GIT = "git"
GITHUB_VERO = "https://api.github.com"


def novita_dello_stack(radice: str) -> Tuple[int, str]:
    """Quante modifiche sono state pubblicate dopo la versione dello stack che c'e' su questo server.
    Restituisce (quante, "") oppure (-1, perche' non si sa). Scarica solo l'elenco: non cambia i file."""
    if not os.path.isdir(os.path.join(radice, ".git")):
        return -1, "lo stack di questo server non è stato scaricato con git"
    ambiente = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        subprocess.run([GIT, "-C", radice, "fetch", "--quiet"], check=True, capture_output=True, timeout=90, env=ambiente)
        r = subprocess.run([GIT, "-C", radice, "rev-list", "--count", "HEAD..@{upstream}"], check=True, capture_output=True,
                           text=True, timeout=30, env=ambiente)
        return int(r.stdout.strip()), ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return -1, "impossibile verificare nel repository la presenza di una nuova versione"


def novita_in_arrivo(radice: str) -> Dict[str, object]:
    """(12/12/2026: "anche il 'cosa cambia in questa versione' mi piace") Che cosa cambia nella versione nuova
    dello stack (gia' scaricata da novita_dello_stack, non installata): il numero di adesso, quello nuovo e le voci di
    docs/novita.md delle versioni in mezzo, lette dalla versione nuova. {} se non si sa."""
    ambiente = dict(os.environ, GIT_TERMINAL_PROMPT="0")

    def nella_nuova(percorso: str) -> str:
        r = subprocess.run([GIT, "-C", radice, "show", f"@{{upstream}}:{percorso}"], check=True, capture_output=True,
                           text=True, timeout=30, env=ambiente)
        return r.stdout

    try:
        with open(os.path.join(radice, "console", "takit_console.py"), encoding="utf-8") as f:
            adesso = novita.versione(f.read())
        nuova = novita.versione(nella_nuova("console/takit_console.py"))
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return {}
    if not (adesso and nuova):
        return {}
    try:
        voci = novita.nuove(nella_nuova("docs/novita.md"), adesso) if nuova != adesso else []
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        voci = []
    return {"adesso": adesso, "nuova": nuova, "voci": voci}


def moduli_che_cambiano(radice: str) -> List[str]:
    """I moduli di cui la versione nuova dello stack (gia' scaricata da novita_dello_stack) cambia i file di
    installazione (servizi/): dopo l'aggiornamento la loro installazione si rifa' da sola (24/11/2026). Nessuno se non
    si sa."""
    try:
        r = subprocess.run([GIT, "-C", radice, "diff", "--name-only", "HEAD", "@{upstream}", "--", "moduli"],
                           check=True, capture_output=True, text=True, timeout=30,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted({p.split("/")[1] for p in r.stdout.split() if len(p.split("/")) > 3 and p.split("/")[2] == "servizi"})


def con_versione(m: dict) -> bool:
    return almeno(m, 3) and isinstance(m.get("versione"), dict)


# Le versioni che lo stack installava fino al 19/11/2026, quando non annotava quale aveva installato: per un
# server di allora "la versione installata" era quella provata con lo stack. Da quando la versione provata
# segue l'ultima uscita (decisione presa: un server nuovo parte dalle versioni piu' recenti), un server gia'
# installato deve sapere da se' che cosa ha: altrimenti cambiare la scheda cambierebbe quello che crede di avere
# e, alla prima "Aggiorna l'installazione", anche quello che ha davvero, senza che nessuno l'abbia chiesto.
# L'ingresso fino al 19/11/2026 usava l'immagine "caddy:2", cioe' l'ultima uscita il giorno dell'installazione: sul
# laboratorio, installato il 16/11/2026, e' la 2.11.7 (uscita il 3/10/2026).
PROVATE_PRIMA = {"identita": "2026.8.3", "portale": "2.0.36", "ingresso": "2.11.7"}


def annota_le_versioni(s, imp: Impianto, installati: Dict[str, dict]) -> Dict[str, str]:
    """Scrive in versioni.json la versione dei moduli installati che non ne hanno una annotata. Restituisce
    quelle annotate adesso. Non cambia mai una versione gia' scritta."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scelte = dict(scelte) if isinstance(scelte, dict) else {}
    nuove = {}
    for mid in installati:
        m = s.moduli.get(mid)
        if m and con_versione(m) and not (isinstance(scelte.get(mid), str) and RE_VERSIONE.match(scelte[mid])):
            nuove[mid] = PROVATE_PRIMA.get(mid, m["versione"]["provata"])
    if nuove:
        scrivi_json(imp.p(*VERSIONI), dict(scelte, **nuove), 0o644)
    return nuove


def annota_una_nuova_installazione(imp: Impianto, mid: str, m: dict, versione: str = "") -> str:
    """Un modulo che si installa adesso prende la versione scelta dal motore (l'ultima pubblicata e assestata, se
    passa il controllo di compatibilita') o, senza, quella di riserva scritta nella scheda; la si annota: da qui in
    poi cambia solo con "Aggiorna alla ..."."""
    versione = versione if versione and RE_VERSIONE.match(versione) else m["versione"]["provata"]
    scelte = leggi_json(imp.p(*VERSIONI))
    scrivi_json(imp.p(*VERSIONI), dict(scelte if isinstance(scelte, dict) else {}, **{mid: versione}), 0o644)
    return versione


def installata(imp: Impianto, mid: str, m: dict) -> str:
    """La versione in uso: quella annotata per questo server (all'installazione o con un aggiornamento). Per un
    modulo non ancora installato, quella provata con lo stack: e' la versione che prenderebbe."""
    scelte = leggi_json(imp.p(*VERSIONI))
    scelta = scelte.get(mid) if isinstance(scelte, dict) else None
    return scelta if isinstance(scelta, str) and RE_VERSIONE.match(scelta) else m["versione"]["provata"]


def piu_nuova(candidata: str, attuale: str) -> bool:
    """Confronta i numeri delle due versioni, pezzo per pezzo. Senza numeri non si sa: non e' piu' nuova."""
    a, b = ([int(x) for x in re.findall(r"\d+", v)] for v in (candidata, attuale))
    return bool(a) and bool(b) and a > b


def impronta_del_modulo(cartella_modulo: str) -> str:
    """Un'impronta corta dei file servizi/ di un modulo: una prova di compatibilita' vale per i file con cui e' stata
    fatta. Se un aggiornamento dello stack li cambia (per esempio per preparare il modulo a una versione nuova), la
    prova si rifa'."""
    tutte = {"servizi": impronte_dei_servizi(cartella_modulo), "prova": impronte_dei_servizi(cartella_modulo, "prova")}
    return hashlib.sha256(json.dumps(tutte, sort_keys=True).encode()).hexdigest()[:16]


def compatibilita(imp: Impianto, mid: str, m: dict, versione: str, cartella_modulo: str) -> dict:
    """Se una versione nuova di un modulo si puo' installare. {"esito", "perche", "quando"}:
    - "compatibile": chi cura lo stack l'ha gia' provata (la scheda la da' come provata), oppure il controllo di
      compatibilita' (o la prova su una copia) e' passato con i file del modulo di adesso;
    - "non-compatibile": il controllo non e' passato, e "perche" dice dove;
    - "da-verificare": il controllo leggero non basta a dirlo (per esempio una versione principale nuova di Authentik):
      serve la prova su una copia, che il server fa da solo di notte (se la scheda lo dice) o a mano. "rimandata" dice
      quante notti la prova si e' rimandata perche' il server non era libero, e "rimandata_perche" l'ultimo motivo;
    - "da-provare": il controllo non c'e' ancora stato, o non si e' potuto fare ("perche" dice perche', "tentativi"
      quante volte di fila), o i file del modulo sono cambiati dopo. Si installano solo le versioni compatibili."""
    provata = str((m.get("versione") or {}).get("provata") or "")
    if versione and provata and not piu_nuova(versione, provata):
        return {"esito": "compatibile", "perche": f"la {versione} è già provata con lo stack", "quando": 0}
    voce = (leggi_json(imp.p(*COMPATIBILITA)) or {}).get(mid)
    voce = voce if isinstance(voce, dict) and voce.get("versione") == versione else {}
    quando = int(voce.get("quando") or 0) if isinstance(voce.get("quando"), (int, float)) else 0
    if voce.get("esito") in ("compatibile", "non-compatibile", "da-verificare") and voce.get("impronta") == impronta_del_modulo(cartella_modulo):
        c = {"esito": voce["esito"], "perche": str(voce.get("perche") or "")[:300], "quando": quando}
        if voce["esito"] == "da-verificare" and isinstance(voce.get("rimandata"), int) and voce["rimandata"] > 0:
            c.update(rimandata=voce["rimandata"], rimandata_perche=str(voce.get("rimandata_perche") or "")[:200])
        return c
    stesso = voce.get("esito") == "da-provare"
    c = {"esito": "da-provare", "perche": str(voce.get("perche") or "")[:300] if stesso else "", "quando": quando if stesso else 0}
    if stesso and isinstance(voce.get("tentativi"), int):
        c["tentativi"] = voce["tentativi"]
    return c


def scrivi_la_prova(imp: Impianto, mid: str, versione: str, esito: str, perche: str, cartella_modulo: str) -> dict:
    """Annota l'esito di un controllo di compatibilita' e restituisce quello che c'era prima per lo stesso modulo."""
    tutte = leggi_json(imp.p(*COMPATIBILITA))
    tutte = tutte if isinstance(tutte, dict) else {}
    prima = tutte.get(mid) if isinstance(tutte.get(mid), dict) else {}
    tutte[mid] = {"versione": versione, "esito": esito, "perche": perche[:300], "quando": int(time.time()),
                  "impronta": impronta_del_modulo(cartella_modulo)}
    if esito == "da-provare":
        # (24/11/2026) quante volte di fila non si e' potuto fare: un guasto passeggero (la rete, un'immagine non ancora
        # pubblicata) non e' un problema da mostrare; due tentativi andati a vuoto si'
        di_fila = prima.get("tentativi") if prima.get("versione") == versione and prima.get("esito") == "da-provare" else 0
        tutte[mid]["tentativi"] = (di_fila if isinstance(di_fila, int) else 0) + 1
    scrivi_json(imp.p(*COMPATIBILITA), tutte, 0o644)
    return prima


def rimanda_la_prova(imp: Impianto, mid: str, versione: str, motivo: str) -> int:
    """La prova su una copia della versione "da verificare" non e' partita stanotte (server non libero): lo annota
    accanto al verdetto, senza cambiarlo. Restituisce quante notti e' stata rimandata finora."""
    tutte = leggi_json(imp.p(*COMPATIBILITA))
    tutte = tutte if isinstance(tutte, dict) else {}
    voce = tutte.get(mid) if isinstance(tutte.get(mid), dict) else {}
    if voce.get("versione") != versione or voce.get("esito") != "da-verificare":
        return 0
    voce["rimandata"] = (voce.get("rimandata") if isinstance(voce.get("rimandata"), int) else 0) + 1
    voce["rimandata_perche"], voce["rimandata_quando"] = motivo[:200], int(time.time())
    scrivi_json(imp.p(*COMPATIBILITA), dict(tutte, **{mid: voce}), 0o644)
    return voce["rimandata"]


def annuncia(imp: Impianto, oggetto: str, riga: str) -> None:
    """L'esito di un controllo di compatibilita', per email, a chi riceve gli avvisi (se la posta e' in uso)."""
    if not imp.posta:
        return
    testo = (riga + ".\n\nNon è stato installato nulla." + (f" La console: {indirizzo_della_console(imp)}\n" if imp.dominio else "\n"))
    riuscito, esito = posta.manda(imp, f"takit {imp.dominio or ''}: {oggetto}".replace("  ", " "), testo)
    print(("✔ avviso inviato: " if riuscito else "! avviso non inviato: ") + esito)


def come_si_dice(nome: str, versione: str, c: dict, si_prova: bool) -> str:
    """In una riga, per il controllo del mattino e per le email: che cosa vuol dire questa versione nuova."""
    if c["esito"] == "compatibile":
        return f"{nome}: è uscita la {versione}, compatibile con lo stack: si può installare"
    if c["esito"] == "non-compatibile":
        return f"{nome}: nuova versione {versione} disponibile, ma non compatibile ({c['perche']})"
    if c["esito"] == "da-verificare":
        return f"{nome}: nuova versione {versione} disponibile, da provare su una copia prima di installarla ({c['perche']})"
    if si_prova:
        return (f"{nome}: disponibile la {versione}: il controllo di compatibilità con lo stack non è ancora stato possibile"
                + (f" ({c['perche']})" if c.get("perche") else "") + ": nuovo tentativo stanotte")
    return f"{nome}: disponibile la {versione}: per questo modulo il controllo automatico non è previsto, sarà installabile dopo la verifica dei manutentori dello stack"


RILASCI_GUARDATI = 30
RILASCI_CON_IL_PASSO = 100           # il massimo che GitHub da' in una risposta
RE_PROVA = re.compile(r"(alpha|beta|rc|dev|pre|next)", re.I)


def versione_del_rilascio(etichetta, togli: str = "") -> str:
    """Il numero di versione scritto nel nome di un rilascio ("version/2026.8.5", "v2.11.7", "5.0.10"), o ""."""
    if not isinstance(etichetta, str):
        return ""
    if togli and etichetta.startswith(togli):
        etichetta = etichetta[len(togli):]
    versione = etichetta[1:] if re.match(r"^v\d", etichetta) else etichetta
    return versione if RE_VERSIONE.match(versione) and re.match(r"^\d", versione) and not RE_PROVA.search(versione) else ""


# (4/12/2026: "le nuove installazioni devono sempre partire dalle versioni piu' recenti pubblicate", e alla
# domanda "l'ultima uscita o l'ultima uscita da almeno tre giorni" ha scelto la seconda.) Un modulo che si installa
# per la prima volta parte dalla versione piu' nuova che e' rimasta senza correzioni per questi giorni. Non basta
# "pubblicata da tre giorni": TAK Portal tra l'1 e il 3/12/2026 ha pubblicato cinque versioni, ognuna per correggere
# la precedente, e il 4/12 "la piu' nuova con almeno tre giorni" sarebbe stata la 2.1.0, cioe' proprio quella con i
# difetti corretti dopo.
GIORNI_SENZA_CORREZIONI = 3


def quando_pubblicato(rilascio: dict) -> float:
    """Quando e' stato pubblicato un rilascio (secondi), 0 se GitHub non lo dice in un modo che capisco."""
    try:
        return float(calendar.timegm(time.strptime(str(rilascio.get("published_at"))[:19], "%Y-%m-%dT%H:%M:%S")))
    except (ValueError, TypeError, OverflowError):
        return 0.0


def rilasci_grezzi(base: str, progetto: str, quanti: int = 30, gia: Optional[dict] = None) -> Tuple[list, str]:
    """Gli ultimi rilasci di un progetto cosi' come li da' GitHub, e "" oppure perche' non si sanno. "gia" (un
    dizionario che vale per un controllo solo) evita di chiedere due volte la stessa cosa: la versione piu' nuova e le
    sue novita' si leggono dalla stessa risposta."""
    chiave = (base, progetto, quanti)
    if gia is not None and chiave in gia:
        return gia[chiave]
    richiesta = urllib.request.Request(f"{base}/repos/{progetto}/releases?per_page={quanti}",
                                       headers={"User-Agent": "takit-stack", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as r:
            rilasci = json.loads(r.read(16 << 20).decode("utf-8"))
        risposta = (rilasci, "") if isinstance(rilasci, list) else ([], "GitHub non dice quali sono i rilasci")
    except urllib.error.HTTPError as e:
        risposta = ([], f"GitHub risponde {e.code}")
    except (OSError, ValueError):
        risposta = ([], "GitHub non risponde")
    if gia is not None:
        gia[chiave] = risposta
    return risposta


def rilasci_su_github(base: str, progetto: str, togli: str = "", quanti: int = 30,
                      gia: Optional[dict] = None) -> Tuple[List[Tuple[str, float]], str]:
    """Gli ultimi rilasci di un progetto (non le bozze, non le prove): [(versione, quando pubblicata)], e "" oppure
    perche' non si sanno."""
    rilasci, errore = rilasci_grezzi(base, progetto, quanti, gia)
    if errore:
        return [], errore
    versioni = [(v, q) for v, q in ((versione_del_rilascio(r.get("tag_name"), togli), quando_pubblicato(r)) for r in rilasci
                                    if isinstance(r, dict) and not r.get("draft") and not r.get("prerelease")) if v]
    if not versioni:
        return [], "tra gli ultimi rilasci nessuno ha un nome che capisco"
    return versioni, ""


def assestata(rilasci: List[Tuple[str, float]], giorni: float = GIORNI_SENZA_CORREZIONI, passo: int = 0,
              adesso: float = 0.0) -> str:
    """La versione piu' nuova rimasta senza correzioni per almeno "giorni" giorni: pubblicata da almeno tanto, e senza
    che entro quei giorni ne sia uscita una piu' alta (della stessa versione principale, se la scheda dice quanti
    numeri la fanno: una principale nuova non e' la correzione di quella di prima). "" se non ce n'e' nessuna, o se
    GitHub non dice le date."""
    adesso, soglia, migliore = adesso or time.time(), giorni * 86400.0, ""
    for versione, quando in rilasci:
        if not quando or adesso - quando < soglia:
            continue
        if any(q and 0 <= q - quando < soglia and piu_nuova(v, versione)
               and (not passo or principale(v, passo) == principale(versione, passo)) for v, q in rilasci):
            continue
        if not migliore or piu_nuova(versione, migliore):
            migliore = versione
    return migliore


def per_una_installazione_nuova(base: str, m: dict) -> Tuple[List[str], str]:
    """Le versioni da cui far partire un modulo che si installa adesso, dalla preferita in giu', tutte piu' nuove di
    quella di riserva scritta nella scheda: l'ultima assestata e, se e' di una versione principale nuova, anche
    l'ultima assestata della principale di quella di riserva (Authentik: la principale nuova puo' chiedere una prova
    che alla prima installazione non si fa). ([], perche') se non c'e' niente di piu' nuovo o non si sa."""
    riserva, dove = str(m["versione"]["provata"]), m["versione"].get("novita") or {}
    if not dove.get("github"):
        # anche un registro privato (formato 18): non dice quando e' uscita ogni versione, e "rimasta senza correzioni
        # per tre giorni" non si puo' sapere. Vale quella di riserva; le piu' nuove arrivano come avviso.
        return [], ""
    passo = int(dove.get("passo") or 0)
    rilasci, errore = rilasci_su_github(base, dove["github"], dove.get("togli", ""), RILASCI_CON_IL_PASSO if passo else RILASCI_GUARDATI)
    if errore:
        return [], f"ultima versione pubblicata sconosciuta ({errore})"
    candidate = [assestata(rilasci, passo=passo)]
    if passo:
        candidate.append(assestata([(v, q) for v, q in rilasci if principale(v, passo) == principale(riserva, passo)], passo=passo))
    scelte: List[str] = []
    for versione in candidate:
        if versione and versione not in scelte and piu_nuova(versione, riserva):
            scelte.append(versione)
    return scelte, ""


def ultima_su_github(base: str, progetto: str, togli: str = "", attuale: str = "", passo: int = 0,
                     gia: Optional[dict] = None) -> Tuple[str, str]:
    """La versione piu' nuova di un progetto, per numero, tra i suoi ultimi rilasci (non le bozze, non le prove).
    Restituisce (versione, "") oppure ("", perche' non si sa).
    Con "passo" (formato 14: quanti numeri fanno la versione principale) il programma si aggiorna una principale alla
    volta: si propone la piu' nuova della principale subito dopo quella in uso ("attuale"), o di quella in uso se non ne
    e' uscita un'altra. Senza, con Authentik fermo alla 2026.8 e gia' uscite la 2026.11 e la 2027.2, il controllo
    proponeva la 2027.2, che non si puo' installare (ne salta una), e la 2026.11 non la proponeva mai: il server
    restava fermo finche' qualcuno non interveniva a mano (24/11/2026).
    Non quello che GitHub chiama "l'ultimo": per GitHub e' il rilascio fatto per ultimo, e un progetto che ripara
    anche una serie vecchia (Node-RED 4.1 accanto alla 5.0, Authentik con le correzioni per le versioni di prima)
    farebbe sembrare l'ultimo un rilascio piu' vecchio di quello installato, e la versione nuova non si vedrebbe."""
    # con il passo serve piu' storia: i rilasci della principale di mezzo possono non essere tra gli ultimi trenta
    rilasci, errore = rilasci_su_github(base, progetto, togli, RILASCI_CON_IL_PASSO if passo else RILASCI_GUARDATI, gia)
    if errore:
        return "", errore
    versioni = [v for v, _ in rilasci]
    if passo and attuale:
        qui = principale(attuale, passo)
        dopo = sorted({principale(v, passo) for v in versioni if principale(v, passo) > qui})
        if qui and dopo:
            versioni = [v for v in versioni if principale(v, passo) == dopo[0]]
    migliore = versioni[0]
    for versione in versioni[1:]:
        if piu_nuova(versione, migliore):
            migliore = versione
    return migliore, ""


# ---- (2.12.0: "per ogni aggiornamento si potesse consultare una scheda novita' prima di procedere") ----------------
# Le novita' di una versione nuova di un modulo: per lo stack c'erano gia' (docs/novita.md, dal 12/12/2026). Per un
# programma con i rilasci su GitHub sono il testo che il suo progetto scrive a ogni rilascio, ridotto a pochi punti di
# testo semplice (novita.punti_di_un_rilascio), con il rimando alla pagina del rilascio per chi vuole leggerlo intero.
# E' un testo scritto da altri, nella loro lingua: la console lo mostra cosi' com'e', come testo.
VERSIONI_RACCONTATE = 6
RE_ETICHETTA_DI_RILASCIO = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._/-]{0,60}$")
RE_PROGETTO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")


def giorno(quando: float) -> str:
    """Un momento come giorno/mese/anno, come nelle novita' dello stack; "" se non si sa."""
    if not quando:
        return ""
    t = time.gmtime(quando)
    return f"{t.tm_mday}/{t.tm_mon}/{t.tm_year}"


def voce_di_novita(versione: str, data: str, testo, indirizzo: str = "") -> dict:
    punti, altri = novita.punti_di_un_rilascio(testo)
    return {"versione": versione, "data": data, "punti": punti, "altri": altri, "indirizzo": indirizzo}


def novita_su_github(base: str, progetto: str, togli: str, attuale: str, ultima: str, gia: Optional[dict] = None,
                     quanti: int = RILASCI_GUARDATI) -> dict:
    """Che cosa cambia tra la versione in uso e quella nuova: {"voci": [{"versione", "data", "punti", "altri",
    "indirizzo"}], "indirizzo"}, dalla piu' nuova; {} se non si sa. Le versioni saltate in mezzo ci sono anche loro."""
    rilasci, errore = rilasci_grezzi(base, progetto, quanti, gia)
    if errore or not RE_PROGETTO.match(progetto):
        return {}
    voci = []
    for r in rilasci:
        if not isinstance(r, dict) or r.get("draft") or r.get("prerelease"):
            continue
        versione, etichetta = versione_del_rilascio(r.get("tag_name"), togli), r.get("tag_name")
        if not versione or not piu_nuova(versione, attuale) or piu_nuova(versione, ultima):
            continue
        indirizzo = (f"https://github.com/{progetto}/releases/tag/{etichetta}"
                     if RE_ETICHETTA_DI_RILASCIO.match(etichetta) and ".." not in etichetta else "")
        voci.append(voce_di_novita(versione, giorno(quando_pubblicato(r)), r.get("body"), indirizzo))
    voci.sort(key=lambda v: [int(x) for x in re.findall(r"\d+", v["versione"])], reverse=True)
    if not voci:
        return {}
    return {"voci": voci[:VERSIONI_RACCONTATE], "indirizzo": f"https://github.com/{progetto}/releases"}


RE_DATA_DELLE_NOVITA = re.compile(r"^data:\s*(\d{1,2}/\d{1,2}/\d{4})\s*$", re.I)


def scrivi_le_novita(imp: Impianto, mid: str, versione: str, testo: str) -> None:
    """Le novita' che il controllo di compatibilita' di un modulo ha lasciato in $TAKIT_PROVA/novita.txt: testo libero
    (un punto per riga o per voce di elenco); la prima riga puo' essere "data: giorno/mese/anno"."""
    righe = testo.strip().splitlines()
    data = ""
    if righe and RE_DATA_DELLE_NOVITA.match(righe[0].strip()):
        data, righe = RE_DATA_DELLE_NOVITA.match(righe[0].strip()).group(1), righe[1:]
    voce = voce_di_novita(versione, data, "\n".join(righe))
    if not (voce["punti"] or data):
        return
    tutte = leggi_json(imp.p(*NOVITA_DEI_MODULI))
    scrivi_json(imp.p(*NOVITA_DEI_MODULI), dict(tutte if isinstance(tutte, dict) else {},
                                                **{mid: {"versione": versione, "voci": [voce]}}), 0o644)


def novita_del_modulo(imp: Impianto, mid: str, versione: str, trovata: Optional[dict] = None) -> dict:
    """Le novita' della versione nuova di un modulo, da dare alla pagina: quelle lette da GitHub dal controllo degli
    aggiornamenti ("trovata": la voce del modulo in aggiornamenti.json) o quelle lasciate dal controllo di
    compatibilita' del modulo. {} se non ce ne sono."""
    dai_rilasci = (trovata or {}).get("novita") if (trovata or {}).get("ultima") == versione else None
    sue = (leggi_json(imp.p(*NOVITA_DEI_MODULI)) or {}).get(mid)
    sue = sue if isinstance(sue, dict) and sue.get("versione") == versione else None
    con_voci = [d for d in (dai_rilasci, sue) if isinstance(d, dict) and isinstance(d.get("voci"), list) and d["voci"]]
    # prima quelle che dicono qualcosa: un rilascio su GitHub senza testo non copre quelle lette dal modulo
    con_punti = [d for d in con_voci if any(isinstance(v, dict) and v.get("punti") for v in d["voci"])]
    return (con_punti or con_voci or [{}])[0]


def ultima_nel_registro(imp: Impianto, dove: dict) -> Tuple[str, str]:
    """(formato 18) La versione piu' nuova tra le etichette di un'immagine in un registro privato, con l'accesso di sola
    lettura scritto tra i segreti del modulo (i due nomi di "accesso"). Restituisce (versione, "") oppure ("", perche'
    non si sa). Il registro non dice quando e' uscita ogni versione: per un'installazione nuova vale quella provata
    con lo stack (per_una_installazione_nuova guarda solo GitHub), le piu' nuove arrivano come avviso."""
    segreti = leggi_segreti(imp)
    utente, token = (segreti.get(n, "") for n in dove["accesso"])
    if not (utente and token):
        return "", "manca l'accesso alle immagini: si dà con il pulsante del modulo"
    try:
        trovate = registri.versioni(dove["registro"], utente, token)
    except registri.Errore as e:
        return "", str(e)
    if trovate is None:
        return "", "il registro non fa leggere le immagini con l'accesso dato (token scaduto o revocato, o lettura tolta)"
    if not trovate:
        return "", "nel registro non c'è ancora nessuna versione"
    return trovate[-1], ""


def principale(versione: str, passo: int) -> Tuple[int, ...]:
    """I primi "passo" numeri di una versione: la sua versione principale ("2026.8.6" con passo 2 = (2026, 8))."""
    return tuple(int(x) for x in re.findall(r"\d+", versione)[:passo])


def controlla(imp: Impianto) -> int:
    print("== Controllo degli aggiornamenti")
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    prima = (leggi_json(imp.p(*FILE)) or {}).get("moduli", {})
    installati = leggi_installati(imp)
    dopo: Dict[str, dict] = {}
    scoperte = []
    chiesti: dict = {}                    # le risposte di GitHub di questo controllo (rilasci_grezzi)
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if not con_versione(m):
            continue
        if not e_installato(m, mid, installati):
            # (4/12/2026) un modulo non installato non ha una versione da aggiornare: quando lo si installa parte
            # dall'ultima pubblicata e assestata. Prima qui si confrontava con la versione della scheda, che veniva
            # alzata a mano; adesso che non si alza piu', ogni uscita sarebbe diventata un avviso per niente.
            continue
        attuale, dove = installata(imp, mid, m), m["versione"].get("novita") or {}
        voce = {"nome": m["nome"], "installata": attuale, "ultima": "", "nuova": False, "errore": ""}
        if dove.get("github") or dove.get("registro"):
            if dove.get("github"):
                voce["ultima"], voce["errore"] = ultima_su_github(imp.github, dove["github"], dove.get("togli", ""), attuale,
                                                                  int(dove.get("passo") or 0), chiesti)
            else:
                voce["ultima"], voce["errore"] = ultima_nel_registro(imp, dove)
            # (24/11/2026) GitHub che oggi non risponde non fa dimenticare la versione trovata ieri: prima spariva dalla
            # console (con il suo "Aggiorna") e, tornato GitHub, ripartiva l'email come per una versione appena uscita
            gia = str((prima.get(mid) or {}).get("ultima") or "")
            if voce["errore"] and RE_VERSIONE.match(gia) and piu_nuova(gia, attuale):
                voce["ultima"] = gia
            voce["nuova"] = bool(voce["ultima"]) and piu_nuova(voce["ultima"], attuale)
            if voce["nuova"] and dove.get("github"):
                # (2.12.0) che cosa cambia, da far leggere prima di aggiornare. Se oggi GitHub non risponde restano
                # quelle lette l'ultima volta per la stessa versione
                quanti = RILASCI_CON_IL_PASSO if dove.get("passo") else RILASCI_GUARDATI
                lette = ({} if voce["errore"] else
                         novita_su_github(imp.github, dove["github"], dove.get("togli", ""), attuale, voce["ultima"], chiesti, quanti))
                di_prima = prima.get(mid) or {}
                if not lette and di_prima.get("ultima") == voce["ultima"] and isinstance(di_prima.get("novita"), dict):
                    lette = di_prima["novita"]
                if lette:
                    voce["novita"] = lette
        else:
            voce["errore"] = "nessuna fonte per il controllo automatico: da verificare manualmente"
        if voce["nuova"]:
            # (23/11/2026) e se si puo' installare: lo dice il controllo di compatibilita', che e' leggero (non accende
            # nulla) e quindi si fa subito, qui; oppure la scheda, se chi cura lo stack l'ha gia' provata
            c = compatibilita(imp, mid, m, voce["ultima"], s.cartella_di[mid])
            if c["esito"] == "da-provare" and m["versione"].get("prova") and e_installato(m, mid, installati) and imp.file:
                controlla_adesso(imp, mid, m, voce["ultima"], prima.get(mid) or {})
                c = compatibilita(imp, mid, m, voce["ultima"], s.cartella_di[mid])
            voce["riga"] = come_si_dice(m["nome"], voce["ultima"], c, bool(m["versione"].get("prova")))
            print(f"  ! {voce['riga']} (installata {attuale})")
            if (prima.get(mid) or {}).get("ultima") != voce["ultima"]:
                scoperte.append(voce)
        elif voce["errore"]:
            print(f"  {m['nome']}: esito sconosciuto, {voce['errore']}")
        if voce["nuova"] and voce["errore"]:
            print(f"    (impossibile verificare oggi la presenza di un'altra versione: {voce['errore']})")
        else:
            print(f"  ✔ {m['nome']}: {attuale}, ultima versione")
        dopo[mid] = voce
    # dove l'impianto guarda un GitHub finto (le prove) non si va a cercare nemmeno il repository vero dello stack
    quante, perche = novita_dello_stack(imp.radice) if imp.github == GITHUB_VERO else (-1, "su questo impianto il controllo non si fa")
    cambiano = moduli_che_cambiano(imp.radice) if quante > 0 else []
    arrivo = novita_in_arrivo(imp.radice) if quante > 0 else {}
    if quante > 0:
        print(f"  ! Stack: {'è uscita una modifica' if quante == 1 else f'sono uscite {quante} modifiche'} dopo la versione di questo server"
              + (f" (dalla {arrivo['adesso']} alla {arrivo['nuova']})" if arrivo and arrivo["nuova"] != arrivo["adesso"] else ""))
        for v in arrivo.get("voci") or []:
            print(f"    {v['versione']}: " + " ".join(v["punti"][:2])[:300])
    elif quante == 0:
        print("  ✔ Stack: è all'ultima versione")
    else:
        print(f"  Stack: esito sconosciuto, {perche}")
    # Il conto delle modifiche vale per la versione dello stack che c'e' adesso: la si scrive accanto, cosi' dopo
    # un aggiornamento dello stack la console sa che quel conto non dice piu' niente.
    scrivi_json(imp.p(*FILE), {"quando": int(time.time()), "moduli": dopo,
                               "stack": {"nuove": quante, "errore": perche, "cambiano": cambiano, "novita": arrivo,
                                         "versione": misure.versione_dello_stack(imp.radice)}}, 0o644)
    if scoperte and imp.posta:
        righe = [f"{v.get('riga') or v['nome'] + ': disponibile la ' + v['ultima']} (installata {v['installata']})" for v in scoperte]
        testo = ("\n".join(righe) + "\n\nNon è stato installato nulla. L'aggiornamento si esegue dalla pagina del modulo nella console"
                 + (f": {indirizzo_della_console(imp)}\n" if imp.dominio else ".\n"))
        riuscito, esito = posta.manda(imp, f"takit {imp.dominio or ''}: ci sono aggiornamenti".replace("  ", " "), testo)
        print(("✔ avviso inviato: " if riuscito else "! avviso non inviato: ") + esito)
    nuove = [v for v in dopo.values() if v["nuova"]]
    print("\n== In breve")
    if nuove:
        print(f"! {'Un modulo ha' if len(nuove) == 1 else str(len(nuove)) + ' moduli hanno'} una versione nuova: "
              + ", ".join(f"{v['nome']} {v['ultima']}" for v in nuove) + ".")
        print("  Non è stato installato nulla: si aggiorna dalla pagina di ogni modulo.")
    else:
        print(f"✔ Nessuna versione nuova tra i {len(dopo)} moduli controllati.")
    if quante > 0:
        # di quelli accesi su questo server: gli altri si rifanno quando si riaccendono
        accesi = leggi_installati(imp)
        nomi = [s.moduli[x]["nome"] for x in cambiano if x in s.moduli and (accesi.get(x) or {}).get("acceso")]
        print("! Nuova versione dello stack disponibile: nella pagina \"Sistema\" premere \"Aggiorna lo stack all'ultima versione\"."
              + (" Successivamente viene ripetuta automaticamente l'installazione di " + (", ".join(nomi[:-1]) + " e " if len(nomi) > 1 else "")
                 + nomi[-1] + "." if nomi else ""))
    return 0


def controlla_adesso(imp: Impianto, mid: str, m: dict, versione: str, trovata_prima: dict) -> None:
    """Il controllo di compatibilita' di una versione appena trovata, con il motore ("prova-versione"): non accende
    nulla, quindi non aspetta la notte. Il motore lo lancia con la versione scritta in aggiornamenti.json, che qui si
    scrive prima; l'email la manda questo controllo, con il verdetto, non il motore."""
    tutti = leggi_json(imp.p(*FILE)) or {}
    moduli = tutti.get("moduli") if isinstance(tutti.get("moduli"), dict) else {}
    moduli[mid] = dict(trovata_prima, ultima=versione, nuova=True)
    scrivi_json(imp.p(*FILE), dict(tutti, moduli=moduli), 0o644)
    print(f"  verifica della compatibilità di {m['nome']} {versione} con lo stack...", flush=True)
    comando = [sys.executable, os.path.join(QUI, "motore.py"), "modulo", "--fai", "prova-versione", "--modulo", mid,
               "--impianto", imp.file]
    try:
        r = subprocess.run(comando, capture_output=True, text=True, timeout=CONTROLLO_MASSIMO,
                           env=dict(os.environ, TAKIT_PROVA_SENZA_POSTA="1"))
        righe = [x for x in (r.stdout + r.stderr).splitlines() if x.strip() and not x.startswith("== ")]
    except (OSError, subprocess.TimeoutExpired) as e:
        righe = [f"! il controllo non si è potuto lanciare ({type(e).__name__})"]
    for x in righe[-12:]:
        print("    " + x)


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Aggiornamenti dei moduli dello stack.")
    ap.add_argument("comando", choices=("controlla",))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    return controlla(imp)


if __name__ == "__main__":
    sys.exit(main())
