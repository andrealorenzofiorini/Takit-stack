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
import os
import socket
import sys
import threading
import time
import urllib.request
from typing import Dict, List

import posta
import vigilanza
from impianto import (Impianto, almeno, ambiente_azione, carica_stack, file_sicuro, ha_servizi, in_uso,
                      indirizzo_della_console, lancia_e_segui,
                      leggi_impianto, leggi_installati, leggi_json, leggi_segreti, moduli_in_uso, nascondi_segreti,
                      scrivi_json)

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
    chiuso = f"la porta {porta} si apre, ma il collegamento si chiude subito: dentro non ascolta nessuno"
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
            misure[mid] = {"tipo": "errore", "testo": f"la misura non e' riuscita: {str(e)[:120]}"}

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
    print("== Giro di sorveglianza")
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
        print("  avviso trattenuto: gli avvisi per posta sono in pausa fino alle "
              + time.strftime("%H:%M", time.localtime(pausa_fino(imp))) + ".")
    elif caduti or tornati or peggio or rientrati or (finita and (ancora_giu or da_guardare)):
        dove = imp.dominio or "questo server"
        righe = ["Finita la pausa degli avvisi. Quello che non va adesso:"] if finita else []
        righe += [("DA GUARDARE" if dopo[m]["modo"] == "stato" else "NON RISPONDE") + f": {dopo[m]['nome']} ({dopo[m]['testo']})"
                  for m in caduti]
        righe += [("ERRORE" if c["tipo"] == "errore" else "DA GUARDARE") + f": {c['nome']}. {c['testo']}" for c in peggio]
        righe += [f"Tornato a posto: {dopo[m]['nome']}" for m in tornati]
        righe += [f"Tornato a posto: {c['nome']}. {c['testo']}" for c in rientrati]
        altri = [m for m in ancora_giu if m not in caduti]
        if altri:
            righe.append("Ancora fermi da prima: " + ", ".join(dopo[m]["nome"] for m in altri))
        resto = [c for c in da_guardare if c not in peggio]
        if resto:
            righe.append("Ancora da guardare sul server: " + "; ".join(f"{c['nome']} ({c['testo']})" for c in resto))
        if not ancora_giu and not da_guardare:
            righe.append("Adesso risponde tutto.")
        guai = [dopo[m]["nome"] for m in caduti] + [c["nome"] for c in peggio]
        if not guai and finita:
            guai = [dopo[m]["nome"] for m in ancora_giu] + [c["nome"] for c in da_guardare]
        bene = [dopo[m]["nome"] for m in tornati] + [c["nome"] for c in rientrati]
        oggetto = (f"takit {dove}: da guardare {', '.join(guai)}" if guai else f"takit {dove}: tornato a posto {', '.join(bene)}")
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
            print("  avviso non mandato per email: su questo server la posta non è in uso. Si vede nella console.")
    campanello = ""
    if imp.campanello and not ancora_giu:
        indirizzo = leggi_segreti(imp).get("SORVEGLIANZA_CAMPANELLO", "")
        if indirizzo.startswith("https://"):
            try:
                urllib.request.urlopen(indirizzo, timeout=10).close()
                campanello = "suonato"
            except OSError:
                campanello = "non raggiunto"
    scrivi_json(imp.p(*FILE), {"quando": adesso, "moduli": dopo, "ultimo_avviso": avviso, "campanello": campanello,
                               "server": server, "vigilanza": memoria, "sospesi": sospesi}, 0o644)
    print("\n== In breve")
    if ancora_giu:
        print("ERRORE: da guardare: " + ", ".join(dopo[m]["nome"] for m in ancora_giu))
    else:
        misurati = len([x for x in dopo.values() if x["tipo"] != "ignoto"])
        print(f"✔ A posto tutti i {misurati} moduli misurati.")
    for c in da_guardare:
        print(("ERRORE: " if c["tipo"] == "errore" else "  Da guardare: ") + f"{c['nome']}: {c['testo']}")
    if sonde is not None and not da_guardare:
        print(f"✔ A posto i {len([c for c in server if c.get('tipo') == 'ok'])} controlli del server.")
    return 1 if ancora_giu else 0


def ferma_i_rimedi(imp: Impianto, fermi: bool) -> int:
    """Spegne o riaccende i rimedi che la guardia preme da sola. Gli avvisi restano come sono."""
    print("== Rimedi automatici\n\n== In breve")
    if fermi:
        scrivi_json(imp.p(*RIMEDI_FERMI), {"da": int(time.time())}, 0o644)
        print("✔ Rimedi automatici fermi: la sorveglianza continua a misurare e ad avvisare, ma non riavvia più nulla da sola.")
        print("  Restano fermi finché non premi \"Riaccendi i rimedi automatici\": il Riepilogo lo ricorda.")
        return 0
    try:
        os.unlink(imp.p(*RIMEDI_FERMI))
    except OSError:
        pass
    print("✔ Rimedi automatici accesi.")
    return 0


def pausa(imp: Impianto, minuti: int) -> int:
    """Sospende gli avvisi per posta (minuti > 0) o li riaccende (0)."""
    print("== Avvisi per posta")
    if minuti <= 0:
        try:
            os.unlink(imp.p(*PAUSA))
        except OSError:
            pass
        print("\n== In breve\n✔ Gli avvisi per posta sono accesi.")
        return 0
    minuti = max(5, min(PAUSA_MASSIMA, minuti))
    fino = int(time.time()) + minuti * 60
    scrivi_json(imp.p(*PAUSA), {"fino": fino, "da": int(time.time())}, 0o644)
    print("\n== In breve")
    print(f"✔ Avvisi per posta sospesi per {minuti} minuti, fino alle {time.strftime('%H:%M', time.localtime(fino))}.")
    print("  La sorveglianza continua a misurare e a riparare. Alla fine, se qualcosa non va ancora, arriva una email sola.")
    return 0


def main(argomenti: List[str] = None) -> int:
    ap = argparse.ArgumentParser(description="Salute dei moduli dello stack.")
    ap.add_argument("comando", choices=("stato", "giro", "fresco", "pausa", "riprendi", "ferma-rimedi", "riaccendi-rimedi"))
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
    if a.comando in ("pausa", "riprendi"):
        return pausa(imp, a.durata if a.comando == "pausa" else 0)
    if a.comando == "fresco":   # e' il controllo del modulo sorveglianza: l'ultimo giro e' recente?
        ultimo = int((leggi_json(imp.p(*FILE)) or {}).get("quando") or 0)
        if not ultimo:
            print("nessun giro di sorveglianza fatto finora")
            return 1
        minuti = (int(time.time()) - ultimo) // 60
        print(f"ultimo giro {minuti} minuti fa")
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
