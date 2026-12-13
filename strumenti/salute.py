#!/usr/bin/env python3
"""Salute dei moduli: misura se ogni modulo risponde, come dice la sua scheda, e avvisa quando uno cade.

Come si misura un modulo lo dice la voce "controllo" della sua scheda (formato 3):
  tcp    con "porta": la porta locale deve accettare un collegamento
  http   con "porta" (e "percorso"): la pagina locale deve rispondere senza errori del server
  stato  con "file": un file .sh del modulo, che esce con 0 se va tutto bene e dice perche' nell'ultima riga
Dal formato 6 un controllo tcp o http puo' avere un controllo in piu' ("in_piu"): un file come quello di "stato",
lanciato solo se la porta o la pagina rispondono. Serve per un pezzo del modulo che puo' guastarsi anche quando
il resto risponde. Se la scheda nomina anche un "rimedio", a premerlo ci pensa la console (takit_console.py guardia).
Una scheda che non dice come misurare il modulo non e' un errore: il modulo resta "non misurato".

Uso
  salute.py stato --impianto FILE    misura adesso e stampa
  salute.py giro  --impianto FILE    misura, confronta con il giro prima, avvisa per email se qualcosa cambia

  salute.py pausa --durata MINUTI   sospende gli avvisi per posta (lavori in corso); "riprendi" li riaccende

Un modulo e' dato per caduto dopo due giri falliti di fila: un singolo intoppo non manda email.
Il giro fa anche i controlli del server (vigilanza.py): disco, memoria, rete, contenitori, riavvii, orologio.
Durante una pausa degli avvisi la sorveglianza continua a misurare e a riparare; trattiene solo la posta, e
alla fine della pausa dice in una sola email quello che non va ancora.
Solo libreria standard di Python.
"""
import argparse
import http.client
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List

import posta
import vigilanza
from impianto import (RE_SEGRETO_SICURO, Impianto, almeno, ambiente_azione, cambia_segreti, carica_stack, file_sicuro,
                      ha_servizi, in_uso, indirizzo_della_console, lancia_e_segui,
                      leggi_impianto, leggi_installati, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti,
                      riscrivi, scrivi, scrivi_json, togli, togli_segreti)

FILE = ("salute.json",)
PAUSA = ("pausa-avvisi.json",)
RIMEDI_FERMI = ("rimedi-fermi.json",)     # se c'e', la guardia non preme nulla da sola (lo decide chi amministra)
PAUSA_MASSIMA = 240          # minuti: una pausa dimenticata non deve zittire la sorveglianza per giorni


def rimedi_fermi(imp: Impianto) -> bool:
    return isinstance(leggi_json(imp.p(*RIMEDI_FERMI)), dict)


def porte_previste(s, imp: Impianto, installati: dict) -> set:
    """Le porte che i moduli installati aprono apposta verso internet (dalle loro schede), piu' quella del secondo accesso."""
    porte = {int(imp.porta_diretta)} if str(getattr(imp, "porta_diretta", "") or "").isdigit() else set()
    for mid, m in s.moduli.items():
        if (installati.get(mid) or {}).get("acceso"):
            porte |= {i["valore"] for i in m.get("indirizzi", [])
                      if isinstance(i, dict) and i.get("tipo") == "porta" and isinstance(i.get("valore"), int)}
    return porte


def pausa_fino(imp: Impianto) -> int:
    """Fino a quando gli avvisi per posta sono sospesi (0 se non lo sono)."""
    v = leggi_json(imp.p(*PAUSA))
    try:
        return int(v.get("fino") or 0) if isinstance(v, dict) else 0
    except (TypeError, ValueError):
        return 0
ATTESA_RETE = 4
ATTESA_FILE = 30
GIRI_PER_CADERE = 2


def _lancia_il_file(s, imp: Impianto, mid: str, file: str):
    """Lancia un file .sh del modulo. Restituisce (codice, ultima riga scritta), oppure (None, perche' non si puo')."""
    cartella = s.cartella_di[mid]
    percorso, perche = file_sicuro(cartella, file)
    if perche:
        return None, perche
    codice, uscita = lancia_e_segui(["/bin/bash", percorso], cartella, ambiente_azione(imp, mid, cartella, "salute"),
                                    None, ATTESA_FILE)
    righe = [r.strip() for r in nascondi_segreti(uscita, leggi_segreti(imp)).split("\n") if r.strip()]
    return codice, (righe[-1] if righe else "")[:200]


def misura(s, imp: Impianto, mid: str) -> dict:
    """Misura un modulo. Restituisce {"tipo": "ok" | "errore" | "ignoto", "testo": perche'}."""
    esito = _misura(s, imp, mid)
    m = s.moduli[mid]
    in_piu = m["controllo"].get("in_piu") if almeno(m, 6) else None
    if in_piu and esito["tipo"] == "ok":
        # la porta o la pagina rispondono: adesso il pezzo che puo' guastarsi per conto suo
        codice, testo = _lancia_il_file(s, imp, mid, in_piu)
        if codice != 0:
            return {"tipo": "errore", "testo": testo, "modo": "stato", "in_piu": True}
    return esito


SILENZIO_TCP = 1.0     # secondi di silenzio dopo il collegamento che dicono "c'e' qualcuno che aspetta noi"


def porta_con_qualcuno(porta: int) -> str:
    """"" se sulla porta c'e' qualcuno che tiene il collegamento; altrimenti perche' no. Dalla alfa.30: una porta
    pubblicata da Docker si apre sul server anche quando nel contenitore nessuno ascolta (il suo proxy accetta il
    collegamento e lo chiude subito). Il 20/11/2026 in laboratorio una parte del TAK Server non era partita, e le prove
    che aprivano soltanto la porta dicevano di si'."""
    try:
        k = socket.create_connection(("127.0.0.1", porta), timeout=ATTESA_RETE)
    except OSError:
        return f"la porta {porta} non accetta collegamenti"
    chiuso = f"la porta {porta} si apre, ma il collegamento si chiude subito: nessun servizio in ascolto"
    try:
        k.settimeout(SILENZIO_TCP)
        try:
            return chiuso if k.recv(1) == b"" else ""
        except socket.timeout:
            return ""
        except OSError:
            return chiuso
    finally:
        k.close()


def _misura(s, imp: Impianto, mid: str) -> dict:
    m = s.moduli[mid]
    c = m["controllo"]
    if not almeno(m, 3):
        return {"tipo": "ignoto", "testo": ""}
    tipo, porta = c.get("tipo"), c.get("porta")
    if tipo == "tcp" and porta:
        perche = porta_con_qualcuno(porta)
        if perche:
            return {"tipo": "errore", "testo": perche}
        return {"tipo": "ok", "testo": f"porta {porta}"}
    if tipo == "http" and porta:
        k = http.client.HTTPConnection("127.0.0.1", porta, timeout=ATTESA_RETE)
        try:
            k.request("GET", c.get("percorso", "/"), headers={"User-Agent": "takit-salute"})
            codice = k.getresponse().status
        except (OSError, http.client.HTTPException):
            return {"tipo": "errore", "testo": f"la pagina sulla porta {porta} non risponde"}
        finally:
            k.close()
        if codice >= 500:
            return {"tipo": "errore", "testo": f"la pagina sulla porta {porta} risponde con un errore ({codice})"}
        return {"tipo": "ok", "testo": f"pagina sulla porta {porta}"}
    if tipo == "stato" and c.get("file"):
        codice, testo = _lancia_il_file(s, imp, mid, c["file"])
        if codice is None:
            return {"tipo": "errore", "testo": testo}
        return {"tipo": "ok" if codice == 0 else "errore", "testo": testo, "modo": "stato"}
    return {"tipo": "ignoto", "testo": ""}


def misura_tutti(s, imp: Impianto) -> Dict[str, dict]:
    """Misura insieme tutti i moduli del profilo: un modulo lento non fa aspettare gli altri."""
    misure: Dict[str, dict] = {}
    installati = leggi_installati(imp)

    def una(mid: str) -> None:
        m = s.moduli[mid]
        if (m["stato"] == "previsto" or (ha_servizi(m) and not installati.get(mid, {}).get("acceso"))
                or (m["origine"]["uso"] == "interno" and not ha_servizi(m) and not in_uso(s, imp, mid, installati))):
            # non ancora fornito da questo stack, non installato, spento apposta, o un pezzo dello stack che su
            # questo server non si usa (la posta mai impostata, i backup spenti):
            # non e' un guasto e non deve far partire avvisi
            misure[mid] = {"tipo": "ignoto", "testo": ""}
            return
        try:
            misure[mid] = misura(s, imp, mid)
        except Exception as e:  # una misura che si rompe non deve fermare le altre
            misure[mid] = {"tipo": "errore", "testo": f"la misura non è riuscita: {str(e)[:120]}"}

    fili = [threading.Thread(target=una, args=(mid,), daemon=True) for mid in moduli_in_uso(s, imp)]
    for f in fili:
        f.start()
    for f in fili:
        f.join(timeout=ATTESA_FILE + 10)
    return misure


def giro(imp: Impianto, sonde: "vigilanza.Sonde" = None) -> int:
    """Un giro di sorveglianza. Restituisce 0 se nessun modulo e' caduto. Con le "sonde" guarda anche il server."""
    adesso = int(time.time())
    s = carica_stack(imp)
    vecchio = leggi_json(imp.p(*FILE))
    vecchio = vecchio if isinstance(vecchio, dict) else {}
    prima = vecchio.get("moduli", {})
    if s.errori:
        misure = {"schede": {"tipo": "errore", "testo": "le schede hanno errori: " + s.errori[0][:160]}}
        nomi = {"schede": "Schede dei moduli"}
    else:
        misure = misura_tutti(s, imp)
        nomi = {mid: s.moduli[mid]["nome"] for mid in misure}
    dopo, caduti, tornati = {}, [], []
    for mid, x in misure.items():
        v = prima.get(mid) if isinstance(prima.get(mid), dict) else {}
        falliti = int(v.get("falliti") or 0) + 1 if x["tipo"] == "errore" else 0
        giu = falliti >= GIRI_PER_CADERE
        if giu and not v.get("giu"):
            caduti.append(mid)
        if not giu and v.get("giu") and x["tipo"] != "errore":
            tornati.append(mid)
        dopo[mid] = {"tipo": x["tipo"], "testo": x["testo"], "falliti": falliti, "nome": nomi[mid], "modo": x.get("modo", ""),
                     "in_piu": bool(x.get("in_piu")),
                     # "provato": su questo server il controllo e' riuscito almeno una volta. La guardia non preme un
                     # rimedio per un controllo che qui non ha mai detto "a posto": potrebbe essere il controllo a sbagliare
                     "provato": bool(v.get("provato")) or x["tipo"] == "ok",
                     "giu": giu or (bool(v.get("giu")) and x["tipo"] == "errore"),
                     "da": v.get("da", adesso) if v.get("tipo") == x["tipo"] else adesso}
    ancora_giu = [mid for mid, x in dopo.items() if x["giu"]]
    print("== Controllo della sorveglianza")
    for mid, x in dopo.items():
        segno = {"ok": "✔", "errore": "!"}.get(x["tipo"], " ")
        print(f"  {segno} {x['nome']}: " + {"ok": "a posto", "errore": "non va, " + x["testo"]}.get(x["tipo"], "non misurato"))
    # ---- il server: quello che non riguarda un modulo solo
    server, memoria = vecchio.get("server") or [], vecchio.get("vigilanza") or {}
    peggio, rientrati = [], []
    if sonde is not None:
        installati = leggi_installati(imp)
        accesi = {mid for mid, v in installati.items() if isinstance(v, dict) and v.get("acceso")}
        previste = set() if s.errori else porte_previste(s, imp, installati)
        fatti, memoria = vigilanza.controlli(imp, memoria, adesso, accesi, sonde, previste)
        peggio, rientrati = vigilanza.che_cosa_e_cambiato(server, fatti)
        server = fatti
        print("\n== Il server")
        for c in server:
            segno = {"ok": "✔", "errore": "!", "avviso": "!"}.get(c["tipo"], " ")
            print(f"  {segno} {c['nome']}: {c['testo']}")
    da_guardare = [c for c in server if c.get("tipo") in ("avviso", "errore")]
    in_pausa = pausa_fino(imp) > adesso
    finita = bool(vecchio.get("sospesi")) and not in_pausa        # durante la pausa e' successo qualcosa
    avviso, sospesi = "", bool(vecchio.get("sospesi")) and in_pausa
    if (caduti or tornati or peggio or rientrati) and in_pausa:
        sospesi = True
        avviso = "trattenuto: gli avvisi sono in pausa"
        print("  avviso trattenuto: gli avvisi email sono sospesi fino alle "
              + time.strftime("%H:%M", time.localtime(pausa_fino(imp))) + ".")
    elif caduti or tornati or peggio or rientrati or (finita and (ancora_giu or da_guardare)):
        dove = imp.dominio or "questo server"
        righe = ["Fine della sospensione degli avvisi. Anomalie ancora presenti:"] if finita else []
        righe += [("DA VERIFICARE" if dopo[m]["modo"] == "stato" else "NON RISPONDE") + f": {dopo[m]['nome']} ({dopo[m]['testo']})"
                  for m in caduti]
        righe += [("ERRORE" if c["tipo"] == "errore" else "DA VERIFICARE") + f": {c['nome']}. {c['testo']}" for c in peggio]
        righe += [f"Ripristinato: {dopo[m]['nome']}" for m in tornati]
        righe += [f"Ripristinato: {c['nome']}. {c['testo']}" for c in rientrati]
        altri = [m for m in ancora_giu if m not in caduti]
        if altri:
            righe.append("Ancora fermi: " + ", ".join(dopo[m]["nome"] for m in altri))
        resto = [c for c in da_guardare if c not in peggio]
        if resto:
            righe.append("Ancora da verificare sul server: " + "; ".join(f"{c['nome']} ({c['testo']})" for c in resto))
        if not ancora_giu and not da_guardare:
            righe.append("Tutti i moduli rispondono.")
        guai = [dopo[m]["nome"] for m in caduti] + [c["nome"] for c in peggio]
        if not guai and finita:
            guai = [dopo[m]["nome"] for m in ancora_giu] + [c["nome"] for c in da_guardare]
        bene = [dopo[m]["nome"] for m in tornati] + [c["nome"] for c in rientrati]
        oggetto = (f"takit {dove}: da verificare {', '.join(guai)}" if guai else f"takit {dove}: ripristinato {', '.join(bene)}")
        testo = "\n".join(righe) + f"\n\nControllato alle {time.strftime('%H:%M del %d/%m/%Y', time.localtime(adesso))}.\n"
        if imp.dominio:
            testo += f"Console: {indirizzo_della_console(imp)}\n"
        riuscito, esito = posta.manda(imp, oggetto[:200], testo)
        avviso = esito if riuscito else "NON MANDATO: " + esito
        if riuscito:
            print("✔ avviso mandato: " + esito)
        elif imp.posta:
            print("ERRORE: avviso non mandato: " + esito)
        else:       # dove la posta non si usa non e' un errore: quello che e' successo si vede nella console
            print("  avviso non inviato per email: su questo server la posta non è in uso. È visibile nella console.")
    # L'allarme da fuori: a ogni giro in cui tutto risponde il server "suona il campanello" di un servizio esterno, che
    # scrive a chi amministra quando smette di sentirlo (server spento, senza rete, bloccato, o un modulo fermo da un
    # po'). Durante una pausa degli avvisi suona lo stesso: i moduli sono fermi apposta, e il server c'e'.
    campanello = ""
    if imp.campanello and (not ancora_giu or in_pausa):
        indirizzo = leggi_segreti(imp).get(SEGRETO_DEL_CAMPANELLO, "")
        if not difetto_del_campanello(indirizzo):
            campanello = "suonato" if suona(indirizzo)[0] else "non raggiunto"
    scrivi_json(imp.p(*FILE), {"quando": adesso, "moduli": dopo, "ultimo_avviso": avviso, "campanello": campanello,
                               "server": server, "vigilanza": memoria, "sospesi": sospesi}, 0o644)
    print("\n== In breve")
    if ancora_giu:
        print("ERRORE: da verificare: " + ", ".join(dopo[m]["nome"] for m in ancora_giu))
    else:
        misurati = len([x for x in dopo.values() if x["tipo"] != "ignoto"])
        print(f"✔ Tutti i {misurati} moduli controllati funzionano.")
    for c in da_guardare:
        print(("ERRORE: " if c["tipo"] == "errore" else "  Da verificare: ") + f"{c['nome']}: {c['testo']}")
    if sonde is not None and not da_guardare:
        print(f"✔ Superati i {len([c for c in server if c.get('tipo') == 'ok'])} controlli del server.")
    return 1 if ancora_giu else 0


# ---- L'allarme da fuori (il "campanello"), impostato dalla console (24/11/2026). La sorveglianza gira sul server che
# sorveglia: se il server si spegne o perde la rete, non c'e' nessuno che possa scrivere. Serve qualcuno fuori che si
# aspetti di sentirlo. Il meccanismo c'era (voce "campanello" dell'impianto, segreto SORVEGLIANZA_CAMPANELLO), ma si
# poteva impostare solo scrivendo i due file a mano.
SEGRETO_DEL_CAMPANELLO = "SORVEGLIANZA_CAMPANELLO"
RE_CAMPANELLO = re.compile(r"^https://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)(?::\d{1,5})?(?:/[A-Za-z0-9._~+=@:/-]*)?$")
RE_CAMPANELLO_DI_PROVA = re.compile(r"^http://127\.0\.0\.1:\d{1,5}/[A-Za-z0-9._~+=@:/-]*$")
ATTESA_DEL_CAMPANELLO = 10


def difetto_del_campanello(indirizzo: str, dominio: str = "") -> str:
    """Perche' questo indirizzo non va bene come campanello ("" se va bene). Deve stare fuori da questo server."""
    if os.environ.get("TAKIT_PROVA_CAMPANELLO") == "1" and RE_CAMPANELLO_DI_PROVA.match(indirizzo):
        return ""                                           # solo per le prove: un servizio finto su questa macchina
    m = RE_CAMPANELLO.match(indirizzo)
    if not m or not RE_SEGRETO_SICURO.match(indirizzo):
        return ("deve cominciare con https:// e contenere solo lettere senza accento, cifre e i segni . _ ~ + = @ : / - "
                "(come https://hc-ping.com/ seguito dal codice fornito dal servizio)")
    nome = m.group(1).lower()
    if dominio and (nome == dominio.lower() or nome.endswith("." + dominio.lower())):
        return "è un indirizzo di questo stesso server: se il server si spegne non può avvisare nessuno. Serve un servizio esterno"
    return ""


def suona(indirizzo: str):
    """Chiama il campanello. Restituisce (riuscito, com'e' andata)."""
    try:
        richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "takit-stack"})
        with urllib.request.urlopen(richiesta, timeout=ATTESA_DEL_CAMPANELLO) as r:
            return 200 <= r.status < 300, f"ha risposto {r.status}"
    except urllib.error.HTTPError as e:
        return False, f"ha risposto {e.code}" + (": l'indirizzo non corrisponde a un controllo esistente" if e.code == 404 else "")
    except (OSError, ValueError) as e:
        return False, f"non si raggiunge ({type(e).__name__})"


def _scrivi_il_campanello(percorso: str, acceso: bool) -> None:
    """La voce "campanello" del file dell'impianto, ricontrollato prima di metterlo al suo posto."""
    with open(percorso, encoding="utf-8") as f:
        dati = json.load(f)
    if acceso:
        dati["campanello"] = True
    else:
        dati.pop("campanello", None)
    prova = f"{percorso}.prova-{os.getpid()}.json"
    scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
    try:
        leggi_impianto(prova)
    finally:
        togli(prova)
    riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")


def imposta_il_campanello(percorso: str, imp: Impianto, indirizzo: str) -> int:
    """Configura l'allarme esterno. Prima lo prova: se il servizio non risponde non cambia niente."""
    indirizzo = indirizzo.strip()
    print("== Allarme esterno\n\n== In breve")
    difetto = difetto_del_campanello(indirizzo, imp.dominio)
    if difetto:
        print(f"ERRORE: indirizzo non valido: {difetto}.\n  Nessuna modifica.")
        return 1
    riuscito, come = suona(indirizzo)
    if not riuscito:
        print(f"ERRORE: la chiamata di prova all'indirizzo non è riuscita: {come}.\n  Verificare di averlo copiato per intero. Nessuna modifica.")
        return 1
    try:
        cambia_segreti(imp, {SEGRETO_DEL_CAMPANELLO: indirizzo})
        _scrivi_il_campanello(percorso, True)
    except (OSError, ValueError) as e:
        print(f"ERRORE: la chiamata di prova è riuscita, ma è stato impossibile salvare l'impostazione: {str(e)[:200]}.")
        return 1
    dove = urllib.parse.urlsplit(indirizzo).hostname or "il servizio"
    print(f"✔ Allarme esterno configurato: la prima chiamata a {dove} è riuscita.")
    print("  Da ora il server lo chiama a ogni controllo della sorveglianza in cui tutti i moduli rispondono: ogni cinque minuti.")
    print("! Nel servizio vanno configurati: intervallo atteso tra le chiamate, 5 minuti; attesa prima "
          "dell'avviso, 15 minuti.")
    print("! Verificare una volta che l'avviso del servizio arrivi davvero: di solito il servizio ha un pulsante per inviarne uno di prova.")
    return 0


def prova_il_campanello(imp: Impianto) -> int:
    print("== Allarme esterno\n\n== In breve")
    indirizzo = leggi_segreti(imp).get(SEGRETO_DEL_CAMPANELLO, "")
    if not imp.campanello or not indirizzo:
        if os.environ.get("TAKIT_COLLAUDO") == "1":
            # dentro il collaudo: un allarme che non c'e' e' una cosa da fare, non una cosa che si e' rotta
            print("! Allarme esterno non configurato: se il server si spegne o perde la rete, nessuno viene avvisato.")
            return 0
        print("ERRORE: allarme esterno non configurato: se il server si spegne o perde la rete, nessuno viene avvisato.")
        print("  Si configura da questa pagina, con \"Configura l'allarme esterno\".")
        return 1
    if difetto_del_campanello(indirizzo):
        print("ERRORE: l'indirizzo salvato non è valido: va configurato di nuovo.")
        return 1
    riuscito, come = suona(indirizzo)
    dove = urllib.parse.urlsplit(indirizzo).hostname or "il servizio"
    if not riuscito:
        print(f"ERRORE: ho chiamato {dove} e {come}.")
        print("  Se il controllo nel servizio è stato eliminato o modificato, l'allarme va configurato di nuovo.")
        return 1
    ultimo = str((leggi_json(imp.p(*FILE)) or {}).get("campanello") or "")
    print(f"✔ {dove} ha risposto: la chiamata arriva a destinazione.")
    print("  " + {"suonato": "Anche all'ultimo controllo della sorveglianza la chiamata è riuscita.",
                  "non raggiunto": "All'ultimo controllo della sorveglianza, invece, non era riuscita: se si ripete, verificare la rete del server.",
                  }.get(ultimo, "All'ultimo controllo della sorveglianza non è stato chiamato: un modulo era fermo, oppure l'allarme è appena stato configurato."))
    return 0


def togli_il_campanello(percorso: str, imp: Impianto) -> int:
    print("== Allarme esterno\n\n== In breve")
    if not imp.campanello and not leggi_segreti(imp).get(SEGRETO_DEL_CAMPANELLO):
        print("✔ L'allarme esterno non era configurato: nulla da rimuovere.")
        return 0
    try:
        _scrivi_il_campanello(percorso, False)
        togli_segreti(imp, (SEGRETO_DEL_CAMPANELLO,))
    except (OSError, ValueError) as e:
        print(f"ERRORE: impossibile rimuoverlo: {str(e)[:200]}. Configurazione invariata.")
        return 1
    print("✔ Allarme esterno rimosso: il server non chiama più il servizio.")
    print("! Non ricevendo più chiamate, il servizio invierà a breve un avviso: lì il controllo va sospeso o eliminato.")
    print("! Da ora, se il server si spegne o perde la rete, nessuno viene avvisato.")
    return 0


def ferma_i_rimedi(imp: Impianto, fermi: bool) -> int:
    """Spegne o riaccende i rimedi che la guardia preme da sola. Gli avvisi restano come sono."""
    print("== Ripristini automatici\n\n== In breve")
    if fermi:
        scrivi_json(imp.p(*RIMEDI_FERMI), {"da": int(time.time())}, 0o644)
        print("✔ Ripristini automatici disattivati: la sorveglianza continua a controllare e ad avvisare, ma non riavvia più nulla.")
        print("  Restano disattivati fino a \"Riattiva i ripristini automatici\": il Riepilogo lo ricorda.")
        return 0
    try:
        os.unlink(imp.p(*RIMEDI_FERMI))
    except OSError:
        pass
    print("✔ Ripristini automatici attivi.")
    return 0


def pausa(imp: Impianto, minuti: int) -> int:
    """Sospende gli avvisi per posta (minuti > 0) o li riaccende (0)."""
    print("== Avvisi email")
    if minuti <= 0:
        try:
            os.unlink(imp.p(*PAUSA))
        except OSError:
            pass
        print("\n== In breve\n✔ Avvisi email attivi.")
        return 0
    minuti = max(5, min(PAUSA_MASSIMA, minuti))
    fino = int(time.time()) + minuti * 60
    scrivi_json(imp.p(*PAUSA), {"fino": fino, "da": int(time.time())}, 0o644)
    print("\n== In breve")
    print(f"✔ Avvisi email sospesi per {minuti} minuti, fino alle {time.strftime('%H:%M', time.localtime(fino))}.")
    print("  La sorveglianza continua a controllare e a ripristinare i servizi. Al termine, se resta qualche anomalia, arriva una sola email.")
    return 0


def main(argomenti: List[str] = None) -> int:
    ap = argparse.ArgumentParser(description="Salute dei moduli dello stack.")
    ap.add_argument("comando", choices=("stato", "giro", "fresco", "pausa", "riprendi", "ferma-rimedi", "riaccendi-rimedi",
                                        "campanello-imposta", "campanello-prova", "campanello-togli"))
    ap.add_argument("--durata", type=int, default=120, help="per 'pausa': per quanti minuti (al massimo 240)")
    ap.add_argument("--impianto", required=True)
    ap.add_argument("--minuti", type=int, default=30, help="per 'fresco': quanto puo' essere vecchio l'ultimo giro")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando == "giro":
        return giro(imp, vigilanza.Sonde())
    if a.comando in ("ferma-rimedi", "riaccendi-rimedi"):
        return ferma_i_rimedi(imp, a.comando == "ferma-rimedi")
    if a.comando == "campanello-imposta":       # l'indirizzo arriva sull'ingresso: e' un segreto, non va in una riga di comando
        return imposta_il_campanello(a.impianto, imp, sys.stdin.readline())
    if a.comando == "campanello-prova":
        return prova_il_campanello(imp)
    if a.comando == "campanello-togli":
        return togli_il_campanello(a.impianto, imp)
    if a.comando in ("pausa", "riprendi"):
        return pausa(imp, a.durata if a.comando == "pausa" else 0)
    if a.comando == "fresco":   # e' il controllo del modulo sorveglianza: l'ultimo giro e' recente?
        ultimo = int((leggi_json(imp.p(*FILE)) or {}).get("quando") or 0)
        if not ultimo:
            print("nessun controllo della sorveglianza eseguito finora")
            return 1
        minuti = (int(time.time()) - ultimo) // 60
        print(f"ultimo controllo {minuti} minuti fa")
        return 0 if minuti <= a.minuti else 1
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: " + s.errori[0])
        return 2
    misure = misura_tutti(s, imp)
    for mid, x in misure.items():
        print(f"{mid}: {x['tipo']} {x['testo']}".rstrip())
    return 1 if any(x["tipo"] == "errore" for x in misure.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
