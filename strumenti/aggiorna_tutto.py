#!/usr/bin/env python3
"""Aggiorna tutto: un pulsante solo per quello che prima erano tre posti (4/12/2026, Andrea: "tutto il sistema degli
aggiornamenti e' un po' macchinoso").

Non fa niente di suo: mette in coda, uno dopo l'altro, gli stessi pulsanti che si premerebbero a mano, e prima di
passare al successivo guarda com'e' andato quello di prima.

  1. Backup: "Esegui un backup ora", se i backup sono attivi. Se non riesce ci si ferma: niente aggiornamenti senza
     una copia.
  2. Sistema: "Aggiorna lo stack all'ultima versione". Se la versione nuova cambia come e' installato un modulo, la
     console ne rifa' da sola l'installazione (lo fa gia' dal 24/11/2026): si aspetta che abbia finito.
  3. Sistema: "Controlla gli aggiornamenti", che fa anche il controllo di compatibilita' delle versioni nuove.
  4. Per ogni modulo con una versione nuova e compatibile: "Aggiorna alla versione nuova". Quelle non compatibili non
     si toccano, e il riepilogo dice perche'.
  5. Sistema: "Esegui il collaudo del server".
  6. Il riepilogo: una riga per ogni cosa fatta.

Tra un passo e l'altro questo programma finisce e si rimette in coda da solo, in fondo: chi lavora per la console fa una
cosa alla volta, e dopo un aggiornamento dello stack riparte con il codice nuovo. A che punto e' il giro sta in un file
(aggiorna-tutto.json, tra i file di lavoro dello stack), non nella memoria di un programma.

Il pacchetto del TAK Server resta fuori: va scaricato a mano da tak.gov e caricato dalla console.
Non parte mai da solo: un aggiornamento durante un intervento puo' lasciare senza server.

Uso (lo lancia il pulsante "Aggiorna tutto" della pagina Sistema):
  aggiorna_tutto.py --impianto FILE

Solo libreria standard di Python.
"""
import argparse
import os
import secrets
import sys
import time
from typing import Dict, List, Optional

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(os.path.dirname(QUI), "console"))

import aggiornamenti  # noqa: E402
import piano  # noqa: E402
import takit_console as console  # noqa: E402
from impianto import (Impianto, carica_stack, e_installato, in_uso, leggi_impianto, leggi_installati, leggi_json,  # noqa: E402
                      moduli_in_uso, scrivi_json)

UTENTE = console.UTENTE_AGGIORNA_TUTTO  # chi "preme" i passi del giro: cosi' si distinguono da una persona
FILE = console.GIRO_DI_AGGIORNAMENTO
GIRI_MASSIMI = 30                       # quante volte ci si rimette in coda ad aspettare gli altri lavori
VECCHIO = 6 * 3600                      # un giro rimasto a meta' da piu' di cosi' non blocca il pulsante
FASI = console.FASI_DEL_GIRO


def lavori_in_coda(imp: Impianto) -> List[dict]:
    """I pulsanti che aspettano di essere eseguiti (non le richieste di stato o di consegna)."""
    trovati = []
    try:
        nomi = sorted(os.listdir(imp.p(*console.LAVORI)))
    except OSError:
        return []
    for nome in nomi:
        lavoro = console.leggi_lavoro(imp.p(*console.LAVORI, nome))
        if lavoro and lavoro.get("tipo") in ("azione", "pacchetto"):
            trovati.append(lavoro)
    return trovati


def esiti(imp: Impianto) -> List[dict]:
    """I risultati che la console ha ancora, dal piu' vecchio."""
    try:
        nomi = sorted(os.listdir(imp.p(*console.ESITI)))
    except OSError:
        return []
    return [e for e in (leggi_json(imp.p(*console.ESITI, n)) for n in nomi) if isinstance(e, dict)]


def esito_di(imp: Impianto, ident: str) -> Optional[dict]:
    return next((e for e in esiti(imp) if e.get("id") == ident), None)


def in_breve(esito: Optional[dict]) -> str:
    """La prima riga che un pulsante ha scritto dopo "== In breve", senza il segno davanti."""
    return console.prima_riga_in_breve(esito)


def premi(imp: Impianto, modulo: str, azione: str) -> str:
    """Mette in coda un pulsante, come lo metterebbe la pagina. Restituisce il suo numero, per ritrovarne il risultato."""
    lavoro = {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE, "modulo": modulo, "azione": azione}
    if not console.lavoro_valido(lavoro):
        raise ValueError(f"{modulo}/{azione}")
    for d in (console.LAVORI, console.TMP, console.ESITI):
        os.makedirs(imp.p(*d), exist_ok=True)
    console.metti_in_coda(imp, lavoro)
    return lavoro["id"]


def ha_il_pulsante(s, mid: str, aid: str) -> bool:
    return mid in s.moduli and any(a.get("id") == aid for a in s.moduli[mid].get("azioni", []))


def da_aggiornare(imp: Impianto, s) -> Dict[str, List[dict]]:
    """I moduli installati di cui l'ultimo controllo ha trovato una versione nuova: {"si": [...], "no": [...]}, ognuno
    {"modulo", "nome", "versione", "perche"}. "si" sono quelle compatibili con lo stack, nell'ordine di accensione."""
    trovati = (leggi_json(imp.p(*aggiornamenti.FILE)) or {}).get("moduli") or {}
    installati = leggi_installati(imp)
    esce: Dict[str, List[dict]] = {"si": [], "no": []}
    for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli):
        m = s.moduli.get(mid)
        if not m or not aggiornamenti.con_versione(m) or not e_installato(m, mid, installati):
            continue
        ultima = str((trovati.get(mid) or {}).get("ultima") or "")
        if not (ultima and aggiornamenti.RE_VERSIONE.match(ultima)
                and aggiornamenti.piu_nuova(ultima, aggiornamenti.installata(imp, mid, m))):
            continue
        c = aggiornamenti.compatibilita(imp, mid, m, ultima, s.cartella_di[mid])
        voce = {"modulo": mid, "nome": m["nome"], "versione": ultima, "perche": c.get("perche") or ""}
        esce["si" if c.get("esito") == "compatibile" else "no"].append(voce)
    return esce


def riga_del_passo(imp: Impianto, passo: dict) -> str:
    esito = esito_di(imp, passo.get("id", ""))
    if esito is None:
        return f"! {passo['nome']}: esito sconosciuto (il risultato non è più disponibile)"
    bene = esito.get("codice") == 0
    detto = in_breve(esito)
    return f"{'✔' if bene else '✖'} {passo['nome']}" + (f": {detto}" if detto else "")


def riepilogo(imp: Impianto, stato: dict) -> int:
    """Una riga per ogni cosa fatta dal giro, comprese le installazioni che la console ha rifatto da sola dopo
    l'aggiornamento dello stack. Esce con 1 se qualcosa non e' riuscito."""
    righe, male = [], 0
    passi = list(stato.get("passi") or [])
    for passo in passi:
        riga = riga_del_passo(imp, passo)
        male += 0 if riga.startswith("✔") else 1
        righe.append(riga)
    visti = {p.get("id") for p in passi}
    for esito in esiti(imp):
        if (esito.get("utente") == console.UTENTE_DOPO_L_AGGIORNAMENTO and esito.get("azione") in console.DA_SOLO_NEL_PERCORSO
                and int(esito.get("inizio") or 0) >= int(stato.get("inizio") or 0) and esito.get("id") not in visti):
            bene = esito.get("codice") == 0
            male += 0 if bene else 1
            # (12/12/2026) anche gli indirizzi che lo stack rilegge da solo quando la versione nuova li cambia
            come = "ripetuta automaticamente" if esito.get("azione") == "sistema-installa" else "automaticamente,"
            righe.append(f"{'✔' if bene else '✖'} {esito.get('nome') or esito.get('modulo')} ({come}"
                         f"{console.DOPO_L_AGGIORNAMENTO}" + (f": {in_breve(esito)}" if in_breve(esito) else ""))
    for avviso in stato.get("avvisi") or []:
        righe.append(f"! {avviso}")
    minuti = max(1, int((time.time() - int(stato.get("inizio") or time.time())) / 60 + 0.5))
    in_quanto = "in un minuto" if minuti == 1 else f"in {minuti} minuti"
    da_guardare = len(stato.get("avvisi") or [])
    print("== Che cosa è stato fatto")
    for riga in righe:
        print("  " + riga)
    print("\n== In breve")
    if male:
        print(f"ERRORE: l'aggiornamento completo è terminato, ma {male} "
              f"{'passo non è riuscito' if male == 1 else 'passi non sono riusciti'} ({in_quanto}). L'elenco indica quali; "
              "il dettaglio di ciascuno è tra le ultime operazioni.")
        return 1
    quante = "un'anomalia" if da_guardare == 1 else f"{da_guardare} anomalie"
    print(f"✔ Tutto aggiornato e collaudato, {in_quanto}." if not da_guardare else
          f"! Aggiornamento completo terminato {in_quanto}, con {quante} da verificare (nell'elenco).")
    return 0


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Aggiorna tutto: backup, stack, moduli, collaudo.")
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except (ValueError, OSError) as e:
        print(f"ERRORE: {e}")
        return 2
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    file = imp.p(*FILE)
    stato = leggi_json(file)
    stato = stato if isinstance(stato, dict) and isinstance(stato.get("fase"), str) else {}
    in_coda = lavori_in_coda(imp)

    def avanti(fase: str, detto: str) -> int:
        """Annota la fase, si rimette in coda in fondo e dice a che punto si e'."""
        stato.update(fase=fase, giri=0)
        scrivi_json(file, stato, 0o644)
        premi(imp, "sistema", "aggiorna-tutto")
        print("== In breve")
        print(detto)
        return 0

    def passo(nome: str, modulo: str, azione: str) -> None:
        stato.setdefault("passi", []).append({"nome": nome, "id": premi(imp, modulo, azione)})

    if os.environ.get("TAKIT_UTENTE") != UTENTE:
        # ---- una persona ha premuto il pulsante: parte un giro nuovo
        del_giro = [x for x in in_coda if x.get("utente") == UTENTE]
        if stato and del_giro and time.time() - int(stato.get("inizio") or 0) < VECCHIO:
            print("== In breve")
            print(f"! Un aggiornamento completo è già in corso: fase attuale: {FASI.get(stato['fase'], 'in lavorazione')}. "
                  "Attendere il termine: l'avanzamento è nel Riepilogo.")
            return 1
        stato = {"inizio": int(time.time()), "fase": "backup", "passi": [], "avvisi": [], "giri": 0}
        print("== Aggiorna tutto")
        if "copie" in s.moduli and in_uso(s, imp, "copie") and ha_il_pulsante(s, "copie", "copia"):
            passo("Backup preliminare", "copie", "copia")
            print("  1. backup preliminare")
        else:
            stato["avvisi"].append("i backup non sono attivi: aggiornamento eseguito senza backup preliminare (pagina Backup, \"Attiva i backup\")")
            print("  1. ! i backup non sono attivi: si procede senza backup")
        print("  2. aggiornamento dello stack\n  3. aggiornamento dei moduli con una nuova versione compatibile\n  4. collaudo del server")
        return avanti("backup", "✔ Aggiornamento completo avviato: un passo alla volta, con l'avanzamento nel Riepilogo. "
                                "Al termine il resoconto completo è qui, tra le ultime operazioni.")

    # ---- il giro continua
    if not stato:
        print("== In breve\n✔ Nessun aggiornamento completo da proseguire.")
        return 0
    altri = [x for x in in_coda if not (x.get("utente") == UTENTE and x.get("azione") == "aggiorna-tutto")]
    if altri and int(stato.get("giri") or 0) < GIRI_MASSIMI:
        # davanti ci sono altri lavori (le installazioni che la console rifa' dopo l'aggiornamento dello stack, o un
        # pulsante premuto da qualcuno): si lascia il posto e si riprova dopo di loro
        stato["giri"] = int(stato.get("giri") or 0) + 1
        scrivi_json(file, stato, 0o644)
        premi(imp, "sistema", "aggiorna-tutto")
        print(f"== In breve\n✔ Attesa del termine di {len(altri)} operazioni in coda, poi si prosegue con {FASI.get(stato['fase'], 'le fasi successive')}.")
        return 0
    fase, passi = stato["fase"], stato.get("passi") or []

    if fase == "backup":
        fatto = esito_di(imp, passi[-1]["id"]) if passi else None
        if passi and (fatto is None or fatto.get("codice") != 0):
            console.togli(file)
            print("== In breve")
            print("ERRORE: backup preliminare non riuscito, nessun aggiornamento eseguito" + (f" ({in_breve(fatto)})." if in_breve(fatto) else ".")
                  + "\n  Consultare il risultato di \"Esegui un backup ora\" tra le ultime operazioni, risolvere il problema e premere di nuovo \"Aggiorna tutto\".")
            return 1
        passo("Aggiornamento dello stack", "sistema", "aggiorna-stack")
        return avanti("stack", ("✔ Backup eseguito. " if fatto else "") + "Ora l'aggiornamento dello stack.")

    if fase == "stack":
        fatto = esito_di(imp, passi[-1]["id"]) if passi else None
        if (fatto and fatto.get("codice") != 0 and "cambia l'installazione del TAK Server" in str(fatto.get("uscita") or "")
                and not stato.get("ripremuto")):
            # "Aggiorna lo stack" la prima volta si ferma e avvisa che il TAK Server ripartira'; chi ha premuto
            # "Aggiorna tutto" lo ha gia' letto nella conferma: si preme la seconda volta al posto suo
            stato["ripremuto"] = True
            passi.pop()                                  # il tentativo fermato dall'avviso non e' un passo fallito
            stato["passi"] = passi
            stato.setdefault("avvisi", []).append("questa versione dello stack ha modificato l'installazione del TAK Server: "
                                                  "si è riavviato, i telefoni si sono scollegati per qualche minuto")
            passo("Aggiornamento dello stack", "sistema", "aggiorna-stack")
            return avanti("stack", "✔ La nuova versione dello stack ripete l'installazione del TAK Server: si procede, come indicato nella conferma.")
        if ha_il_pulsante(s, "sistema", "aggiornamenti"):
            passo("Controllo delle versioni nuove dei moduli", "sistema", "aggiornamenti")
        return avanti("controllo", "✔ Stack aggiornato. Ora il controllo delle nuove versioni dei moduli."
                      if fatto and fatto.get("codice") == 0 else
                      "! Lo stack non si è aggiornato (il resoconto finale indica il motivo). Si prosegue con i moduli.")

    if fase == "controllo":
        trovate = da_aggiornare(imp, s)
        for v in trovate["si"]:
            passo(f"{v['nome']} alla {v['versione']}", v["modulo"], "sistema-aggiorna")
        for v in trovate["no"]:
            stato.setdefault("avvisi", []).append(f"{v['nome']}: la {v['versione']} non è stata installata"
                                                  + (f" ({v['perche']})" if v["perche"] else " (non risulta compatibile con lo stack)"))
        if ha_il_pulsante(s, "sistema", "collaudo"):
            passo("Collaudo del server", "sistema", "collaudo")
        quanti = len(trovate["si"])
        return avanti("fine", ("✔ Nessun modulo ha una versione nuova da installare." if not quanti else
                               f"✔ {quanti} {'modulo ha' if quanti == 1 else 'moduli hanno'} una nuova versione compatibile: "
                               + ", ".join(f"{v['nome']} {v['versione']}" for v in trovate["si"]) + ".")
                      + " Poi il collaudo.")

    codice = riepilogo(imp, stato)
    console.togli(file)
    return codice


if __name__ == "__main__":
    sys.exit(main())
