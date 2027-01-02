#!/usr/bin/env python3
"""Console takit: la pagina unica dello stack, costruita dalle schede dei moduli.

Che cosa fa
  Legge le schede (moduli/<id>/modulo.json, anche quelle delle estensioni) e mostra una pagina con
  una linguetta per modulo: che cos'e', a che punto e', i suoi pulsanti. Un pulsante lancia un file
  .sh che sta nella cartella del modulo ed e' scritto nella scheda, alla voce "azioni".
  Aggiungere un modulo con i suoi pulsanti non richiede di toccare questo file.

Come e' fatta (come la console di Takit-admin, da cui viene)
  servi    il servizio web. Gira senza privilegi, ascolta solo su 127.0.0.1 e sta dietro
           all'ingresso e al login. Non lancia nulla: scrive una richiesta in una cartella.
  lavora   svuota la cartella delle richieste. Gira come amministratore. Rilegge le schede,
           ricontrolla tutto e solo allora lancia il file.
  La pagina non manda mai comandi: manda il nome di un modulo e il nome di un'azione.

Uso
  takit_console.py servi     --impianto FILE
  takit_console.py lavora    --impianto FILE [--sempre]
  takit_console.py stato     --impianto FILE
  takit_console.py anteprima --impianto FILE --esce pagina.html

Solo libreria standard di Python.
"""
import argparse
import base64
import fcntl
import getpass
import grp
import hashlib
import hmac
import http.server
import json
import os
import re
import secrets
import shutil
import ssl
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import zipfile
from typing import BinaryIO, Dict, List, Optional, Tuple

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE_STACK = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE_STACK, "strumenti"))
import aggiornamenti  # noqa: E402
import canali  # noqa: E402
import controlla  # noqa: E402
import copie as backup  # noqa: E402
import misure as macchina  # noqa: E402  (qui dentro "misure" sono gia' quelle della salute dei moduli)
import piano  # noqa: E402
import posta  # noqa: E402
import salute  # noqa: E402
from impianto import (ATTESA_SCRIPT, RE_EMAIL, RIMANDATA, RISPOSTE, Impianto, ambiente_azione, carica_stack, classe_del_modulo, domande_di,  # noqa: E402,F401
                      in_uso, indirizzo_della_console, nome_della_pagina, NOMI_CHE_SI_CAMBIANO, PERCHE_FISSI,
                      impronte_dei_servizi, servizi_cambiati,
                      domande_senza_risposta, e_installato, interfacce_pronte, risposte_del_modulo,
                      file_sicuro, ha_servizi, lancia_e_segui, leggi, leggi_impianto, leggi_installati, leggi_json,
                      leggi_segreti, moduli_in_uso, nascondi_segreti, pulisci_uscita, scrivi, scrivi_json, togli)

# quello che la console sa fare da sola su ogni modulo che ha i suoi servizi: non sta nelle schede
AZIONI_DI_SISTEMA = {"sistema-installa": "Installa", "sistema-spegni": "Spegni", "sistema-riavvia": "Riavvia",
                     "sistema-registro": "Mostra il registro", "sistema-aggiorna": "Aggiorna alla nuova versione",
                     "sistema-risposte": "Salva i dati dell'installazione",
                     "sistema-errori": "Mostra solo gli errori",
                     # (23/11/2026) la versione nuova trovata dal controllo: il controllo di compatibilita' (leggero,
                     # parte anche da solo) e, per quello che non sa dire, la prova su una copia (solo a mano)
                     "sistema-prova-versione": "Controlla la compatibilità della nuova versione",
                     "sistema-prova-a-fondo": "Prova la nuova versione su una copia",
                     # solo per i moduli aggiuntivi: quelli necessari si spengono, non si tolgono
                     "sistema-disinstalla": "Disinstalla",
                     # solo per i moduli aggiuntivi gia' disinstallati: "Disinstalla" i dati li lascia apposta
                     "sistema-cancella-dati": "Elimina i dati residui"}
# Il modulo "sistema" fino al 19/11/2026 si chiamava "console": i risultati salvati con quel nome sono suoi
MODULI_DI_PRIMA = {"console": "sistema"}
# Che cosa si perde quando un pezzo dello stack di cui si puo' fare a meno non e' in uso. Il Riepilogo lo dice,
# come avviso e non come guasto: chi amministra puo' decidere di farne a meno, ma deve saperlo.
SENZA = {
    "posta": ("Posta non in uso",
              "Un modulo fermo si nota solo aprendo questa pagina: non viene inviata alcuna email. Senza posta, inoltre, il "
              "login non offre \"Password dimenticata?\" e il portale non invia le sue email."),
    "copie": ("Backup automatici non attivi",
              "Un guasto del disco di questo server comporterebbe la perdita di utenti, certificati e dati dei moduli."),
}
# le due che possono portare con se' le risposte alle domande dell'installazione (voce "servizi.chiede")
CON_RISPOSTE = ("sistema-installa", "sistema-risposte")

VERSIONE = "2.12.0"

LAVORI = ("servizio", "lavori")          # ci scrive il servizio web, li svuota chi lavora
TMP = ("servizio", "tmp")
# (13/12/2026) i fatti della sorveglianza (un riavvio non chiesto) che chi amministra ha segnato come visti: escono
# dalle cose da fare. Li scrive il servizio web; restano nella pagina Sorveglianza finche' la sorveglianza li mostra.
VISTI = ("servizio", "visti.json")
STATO = ("pubblico", "stato.json")       # da qui in giu' scrive solo chi lavora
ESITI = ("pubblico", "esiti")
IN_CORSO = ("pubblico", "in-corso.json")
IN_CORSO_TESTO = ("pubblico", "in-corso.txt")
BLOCCO = ("pubblico", ".blocco")
# Il secondo accesso: si entra con una password, senza passare dal login. Serve il primo giorno, quando
# ingresso e login non ci sono ancora, e resta di riserva finche' l'amministratore non lo chiude.
# Il file c'e' finche' l'accesso e' aperto; dentro c'e' solo l'impronta della password, mai la password.
ACCESSO = ("pubblico", "accesso-diretto.json")
UTENTE_DIRETTO = "accesso-diretto"
# Chi risulta aver premuto i pulsanti che lo stack preme da solo, ogni notte (voce "ogni_notte" di un'azione).
UTENTE_DI_NOTTE = "takit-di-notte"
UTENTE_DI_GUARDIA = "takit-di-guardia"     # chi ha premuto un rimedio: lo stack, da solo, dopo un giro di sorveglianza
# (24/11/2026) chi rifa' le installazioni e il controllo degli aggiornamenti subito dopo un aggiornamento dello stack
UTENTE_DOPO_L_AGGIORNAMENTO = "takit-dopo-aggiornamento"
# chi "preme" i passi del giro "Aggiorna tutto" (strumenti/aggiorna_tutto.py), e il file in cui il giro tiene il punto
UTENTE_AGGIORNA_TUTTO = "takit-aggiorna-tutto"
GIRO_DI_AGGIORNAMENTO = ("aggiorna-tutto.json",)
FASI_DEL_GIRO = {"backup": "il backup", "stack": "l'aggiornamento dello stack",
                 "controllo": "il controllo delle versioni nuove", "fine": "gli aggiornamenti dei moduli e il collaudo"}


RE_NUMERO_DI_VERSIONE = re.compile(r"^[0-9A-Za-z.+-]{1,40}$")


def novita_valide(d, visto=None) -> dict:
    """Le novita' della versione nuova scritte dal controllo degli aggiornamenti, controllate prima di darle alla
    pagina: {"adesso", "nuova", "voci": [{"versione", "data", "punti"}], "visto"}, oppure {} se non ci sono o sono
    rovinate. "visto": quando le ha lette il controllo (puo' essere uscita un'altra versione, dopo)."""
    if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and RE_NUMERO_DI_VERSIONE.match(d[k])
                                          for k in ("adesso", "nuova")):
        return {}
    voci = []
    for v in d.get("voci") if isinstance(d.get("voci"), list) else []:
        if not (isinstance(v, dict) and isinstance(v.get("versione"), str) and RE_NUMERO_DI_VERSIONE.match(v["versione"])):
            continue
        punti = [x[:600] for x in (v.get("punti") if isinstance(v.get("punti"), list) else []) if isinstance(x, str) and x.strip()]
        voci.append({"versione": v["versione"], "data": v["data"][:40] if isinstance(v.get("data"), str) else "",
                     "punti": punti[:12]})
    return {"adesso": d["adesso"], "nuova": d["nuova"], "voci": voci[:8],
            "visto": visto if isinstance(visto, int) and not isinstance(visto, bool) and visto > 0 else 0}


RE_NOTE_SU_GITHUB = re.compile(r"^https://github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}/releases"
                               r"(/tag/[0-9A-Za-z][0-9A-Za-z._/-]{0,60})?$")


def novita_di_un_modulo(d) -> Optional[dict]:
    """(2.12.0) Le novita' della versione nuova di un modulo, controllate prima di darle alla pagina: {"voci":
    [{"versione", "data", "punti", "altri", "indirizzo"}], "indirizzo"}, oppure None se non ci sono. Sono testo scritto
    da altri (il progetto del programma, su GitHub, o chi lo pubblica): solo testo corto, e come rimando solo una
    pagina dei rilasci su GitHub."""
    if not isinstance(d, dict):
        return None
    rimando = lambda x: x if isinstance(x, str) and RE_NOTE_SU_GITHUB.match(x) and ".." not in x else ""  # noqa: E731
    voci = []
    for v in d.get("voci") if isinstance(d.get("voci"), list) else []:
        if not (isinstance(v, dict) and isinstance(v.get("versione"), str) and RE_NUMERO_DI_VERSIONE.match(v["versione"])):
            continue
        punti = [x[:300] for x in (v.get("punti") if isinstance(v.get("punti"), list) else []) if isinstance(x, str) and x.strip()]
        altri = v.get("altri") if isinstance(v.get("altri"), int) and not isinstance(v.get("altri"), bool) else 0
        voci.append({"versione": v["versione"], "data": v["data"][:40] if isinstance(v.get("data"), str) else "",
                     "punti": punti[:12], "altri": max(0, min(altri, 999)), "indirizzo": rimando(v.get("indirizzo"))})
    return {"voci": voci[:8], "indirizzo": rimando(d.get("indirizzo"))} if voci else None


def passaggio_del_giro(esito: dict) -> bool:
    """Il giro "Aggiorna tutto" tra un passo e l'altro si rimette in coda, e ogni volta lascia un risultato di una riga
    ("Backup fatto. Adesso aggiorno lo stack."). Tra le ultime operazioni farebbero cinque voci uguali: si vedono i
    passi veri (il backup, lo stack, il collaudo) e il riepilogo alla fine. Un passaggio andato male resta in vista."""
    return (esito.get("utente") == UTENTE_AGGIORNA_TUTTO and esito.get("azione") == "aggiorna-tutto"
            and esito.get("codice") == 0 and "== Che cosa è stato fatto" not in str(esito.get("uscita") or ""))


def giro_in_corso(imp: Impianto) -> Optional[dict]:
    """A che punto e' il giro "Aggiorna tutto", per il Riepilogo: {"fase", "sta_facendo", "inizio"}; None se non ce n'e'
    uno (o se e' rimasto a meta' da piu' di sei ore: chi lavora si e' fermato, e il pulsante ne fa partire un altro)."""
    giro = leggi_json(imp.p(*GIRO_DI_AGGIORNAMENTO))
    if not isinstance(giro, dict) or giro.get("fase") not in FASI_DEL_GIRO:
        return None
    try:
        inizio = int(giro.get("inizio") or 0)
    except (TypeError, ValueError):
        return None
    if not 0 <= time.time() - inizio < 6 * 3600:
        return None
    return {"fase": giro["fase"], "sta_facendo": FASI_DEL_GIRO[giro["fase"]], "inizio": inizio}


# ---- (12/12/2026) Il giro a tappe: la pagina fa vedere il percorso mentre lo si percorre ----
# Il giro tiene in un file i passi che ha gia' messo in coda ("passi": nome e numero del lavoro). Com'e' andato ognuno
# lo dicono i risultati; se sta lavorando adesso lo dice il lavoro in corso; se aspetta, la coda. Quello che viene
# dopo non e' ancora in coda (il giro lo decide un passo alla volta): lo si sa dalla fase.
TAPPE_CHE_RESTANO = {"backup": ("stack", "controllo", "moduli", "collaudo"), "stack": ("controllo", "moduli", "collaudo"),
                     "controllo": ("moduli", "collaudo"), "fine": ()}
NOMI_DELLE_TAPPE = {"stack": "Aggiornamento dello stack", "controllo": "Controllo delle versioni nuove dei moduli",
                    "moduli": "Moduli con una nuova versione", "collaudo": "Collaudo del server"}
# le tappe che esistono solo se il Sistema ha quel pulsante (come fa il giro)
PULSANTE_DELLA_TAPPA = {"controllo": "aggiornamenti", "collaudo": "collaudo"}
TAPPE_MASSIME = 40


def prima_riga_in_breve(esito: Optional[dict]) -> str:
    """La prima riga che un pulsante ha scritto dopo "== In breve", senza il segno davanti."""
    testo = str((esito or {}).get("uscita") or "")
    dopo = testo.split("== In breve", 1)[1] if "== In breve" in testo else testo
    for riga in dopo.splitlines():
        riga = riga.strip()
        if riga and not riga.startswith("=="):
            for segno in ("✔ ", "! ", "ERRORE: ", "✖ "):
                if riga.startswith(segno):
                    riga = riga[len(segno):]
            return riga[:220]
    return ""


# (12/12/2026) Finito il giro, il suo riepilogo resta in cima al Riepilogo finche' chi amministra non lo toglie (la
# pagina se lo ricorda sul dispositivo), al massimo per una settimana.
GIRO_FINITO_GIORNI = 7
SEGNO_DELLA_RIGA = (("✔ ", "fatta"), ("✖ ", "male"), ("! ", "guardare"))
DOPO_L_AGGIORNAMENTO = " dopo l'aggiornamento dello stack)"
# i pulsanti che lo stack preme da solo dopo un aggiornamento e che il percorso fa vedere, con come lo dice
DA_SOLO_NEL_PERCORSO = {"sistema-installa": "ripetuta automaticamente", "rileggi-indirizzi": "automaticamente,"}


def riga_del_giro(testo: str) -> Tuple[str, str]:
    """Una riga "nome: com'e' andata" del riepilogo di un giro, divisa. Il nome di un'installazione rifatta da sola ha
    gia' i due punti ("Ingresso (Caddy): Aggiorna l'installazione (rifatta ...)"): li' si divide dopo la parentesi."""
    if DOPO_L_AGGIORNAMENTO in testo:
        fine = testo.index(DOPO_L_AGGIORNAMENTO) + len(DOPO_L_AGGIORNAMENTO)
        return testo[:fine], testo[fine:].lstrip(": ").strip()
    if ": " in testo:
        nome, detto = testo.split(": ", 1)
        return nome, detto
    return testo, ""


def riepilogo_del_giro(uscita: str) -> Tuple[List[dict], str, str]:
    """Il riepilogo di un giro "Aggiorna tutto": le righe "Che cosa è stato fatto" come tappe {"nome", "stato",
    "detto"}, la riga "in breve" senza il segno davanti, e il suo tipo (ok, avviso, errore)."""
    tappe: List[dict] = []
    breve, tipo, sezione = "", "", ""
    for riga in uscita.splitlines():
        pulita = riga.strip()
        if pulita.startswith("== "):
            sezione = pulita[3:].strip().lower()
            continue
        if not pulita:
            continue
        if sezione == "che cosa è stato fatto":
            for segno, stato in SEGNO_DELLA_RIGA:
                if pulita.startswith(segno):
                    testo = pulita[len(segno):]
                    if stato == "guardare":
                        tappe.append({"nome": "", "stato": "guardare", "detto": (testo[:1].upper() + testo[1:])[:300]})
                    else:
                        nome, detto = riga_del_giro(testo)
                        tappe.append({"nome": nome[:160], "stato": stato, "detto": (detto[:1].upper() + detto[1:])[:300]})
                    break
        elif sezione == "in breve" and not breve:
            for segno, quale in (("✔ ", "ok"), ("! ", "avviso"), ("ERRORE: ", "errore"), ("✖ ", "errore")):
                if pulita.startswith(segno):
                    pulita, tipo = pulita[len(segno):], quale
                    break
            breve = (pulita[:1].upper() + pulita[1:])[:300]
    return tappe[:TAPPE_MASSIME], breve, tipo


def giro_finito(imp: Impianto) -> Optional[dict]:
    """L'ultimo giro "Aggiorna tutto" finito (bene o male) negli ultimi giorni: {"id", "fine", "tipo", "breve",
    "tappe"}. None se non ce n'e', o se dopo ne e' partito un altro (lo fa vedere giro_dal_vivo)."""
    try:
        nomi = sorted(os.listdir(imp.p(*ESITI)), reverse=True)
    except OSError:
        return None
    for n in nomi[:ESITI_TENUTI]:
        e = leggi_json(imp.p(*ESITI, n))
        if not isinstance(e, dict) or e.get("azione") != "aggiorna-tutto":
            continue
        if e.get("utente") != UTENTE_AGGIORNA_TUTTO:
            if e.get("codice") == 0:
                return None        # dopo, una persona ha fatto partire un altro giro
            continue               # "un giro e' gia' in corso", schede con errori: non e' partito niente
        if passaggio_del_giro(e):
            return None            # un giro e' a meta'
        try:
            fine = int(e.get("fine") or 0)
        except (TypeError, ValueError):
            return None
        if fine < time.time() - GIRO_FINITO_GIORNI * 86400 or not RE_LAVORO.match(str(e.get("id") or "")):
            return None
        tappe, breve, tipo = riepilogo_del_giro(str(e.get("uscita") or ""))
        return {"id": e["id"], "fine": fine, "tipo": tipo or ("ok" if e.get("codice") == 0 else "errore"),
                "breve": breve, "tappe": tappe}
    return None


def giro_dal_vivo(imp: Impianto, coda: List[str], corso: Optional[dict], pulsanti: Optional[set] = None) -> Optional[dict]:
    """Il giro "Aggiorna tutto" letto adesso, con le sue tappe: quello di giro_in_corso piu' "tappe", un elenco di
    {"nome", "stato", "detto"}. "stato": "fatta", "male", "in_corso", "in_coda" (e' il prossimo), "da_fare", "saltata",
    "persa" (il risultato non c'e' piu'). "pulsanti": quelli che il Sistema ha su questo server, se si sanno.
    Lo stato scritto da chi lavora resta fermo per tutta la durata di un passo: questo si legge a ogni richiesta."""
    giro = giro_in_corso(imp)
    if giro is None:
        return None
    scritto = leggi_json(imp.p(*GIRO_DI_AGGIORNAMENTO)) or {}
    passi = [p for p in scritto.get("passi") or [] if isinstance(p, dict) and isinstance(p.get("nome"), str)
             and RE_LAVORO.match(str(p.get("id") or ""))][:TAPPE_MASSIME]
    # i risultati lasciati da quando il giro e' partito (il nome del file comincia con il suo millesimo di secondo)
    fatti: Dict[str, dict] = {}
    rifatte: List[dict] = []
    try:
        nomi = sorted(os.listdir(imp.p(*ESITI)))
    except OSError:
        nomi = []
    for n in nomi:
        if not n[:15].isdigit() or int(n[:15]) < giro["inizio"] * 1000:
            continue
        e = leggi_json(imp.p(*ESITI, n))
        if not isinstance(e, dict):
            continue
        fatti[str(e.get("id") or "")] = e
        if e.get("utente") == UTENTE_DOPO_L_AGGIORNAMENTO and e.get("azione") in DA_SOLO_NEL_PERCORSO:
            rifatte.append(e)
    in_corso = str((corso or {}).get("id") or "")

    def tappa(nome: str, stato: str, detto: str = "") -> dict:
        return {"nome": nome[:120], "stato": stato, "detto": detto[:220]}

    tappe: List[dict] = []
    if not any(p["nome"].startswith("Backup") for p in passi):
        tappe.append(tappa("Backup preliminare", "saltata", "I backup non sono attivi: l'aggiornamento procede senza un backup preliminare."))
    for i, p in enumerate(passi):
        e = fatti.get(p["id"])
        if e is not None:
            tappe.append(tappa(p["nome"], "fatta" if e.get("codice") == 0 else "male", prima_riga_in_breve(e)))
        elif p["id"] == in_corso:
            tappe.append(tappa(p["nome"], "in_corso"))
        elif any(n.endswith(f"-{p['id']}.json") for n in coda) or not any(q["id"] in fatti for q in passi[i + 1:]):
            tappe.append(tappa(p["nome"], "in_coda"))
        else:
            tappe.append(tappa(p["nome"], "persa"))
        if p["nome"] == "Aggiornamento dello stack" and i == max(j for j, q in enumerate(passi) if q["nome"] == p["nome"]):
            # le installazioni che la console rifa' da sola dopo l'aggiornamento dello stack: il giro le aspetta
            for e in rifatte:
                tappe.append(tappa(f"{e.get('nome') or e.get('modulo')} ({DA_SOLO_NEL_PERCORSO[e['azione']]}"
                                   f"{DOPO_L_AGGIORNAMENTO}", "fatta" if e.get("codice") == 0 else "male", prima_riga_in_breve(e)))
            if corso and corso.get("utente") == UTENTE_DOPO_L_AGGIORNAMENTO and corso.get("azione", "sistema-installa") in DA_SOLO_NEL_PERCORSO:
                tappe.append(tappa(f"{corso.get('nome') or 'Installazione'} "
                                   f"({DA_SOLO_NEL_PERCORSO[corso.get('azione', 'sistema-installa')]}{DOPO_L_AGGIORNAMENTO}", "in_corso"))
    for chiave in TAPPE_CHE_RESTANO[giro["fase"]]:
        if pulsanti is not None and chiave in PULSANTE_DELLA_TAPPA and PULSANTE_DELLA_TAPPA[chiave] not in pulsanti:
            continue
        tappe.append(tappa(NOMI_DELLE_TAPPE[chiave], "da_fare",
                           "L'elenco è nel controllo delle versioni." if chiave == "moduli" else ""))
    tappe.append(tappa("Riepilogo", "da_fare", "Operazioni eseguite e anomalie da verificare."))
    return dict(giro, tappe=tappe[:TAPPE_MASSIME])
STACK_AL_LAVORO = ("servizio", "stack-al-lavoro.txt")     # la versione dello stack con cui chi lavora e' partito
# (24/11/2026) Mentre lo stack rifa' da solo delle installazioni i moduli si fermano apposta per qualche minuto: gli
# avvisi per posta della sorveglianza si trattengono, come fa gia' il ripristino. La pausa e' segnata come sua ("chi"),
# dura al massimo tanto per ogni installazione, e finisce poco dopo l'ultima: il tempo di un giro di sorveglianza, che
# trova i moduli tornati a posto senza scriverlo a nessuno. Se alla fine qualcosa non va, la sorveglianza lo scrive.
PAUSA_DEI_LAVORI_DA_SOLI = "dopo-aggiornamento"
MINUTI_PER_INSTALLAZIONE = 30
MINUTI_DOPO_L_ULTIMA = 6
RIMEDI = ("rimedi.json",)                  # quando sono stati premuti i rimedi, modulo per modulo
GIA_DETTO = "_detto"                       # in quel file: quando si e' detto per posta che un rimedio non basta
# Le protezioni contro i rimedi a catena (l'impostazione e' quella del "Guard Dog" di infra-TAK, riscritta):
PAUSA_DOPO_L_AVVIO = 15 * 60               # a server appena acceso i moduli stanno ancora partendo: non si tocca nulla
PAUSA_TRA_RIMEDI = 15 * 60                 # dopo un rimedio si aspetta che faccia effetto
GIRI_PER_RIAVVIARE = 3                     # un modulo che non risponde proprio: dopo tre giri (15 minuti) lo si fa ripartire
MODULI_FERMI_INSIEME = 3                   # tanti moduli fermi nello stesso momento: la causa non e' in nessuno di loro
CARICO_CHE_FRENA = 2.0                     # carico per processore oltre il quale non si riavvia nulla: peggiorerebbe
RIMEDI_AL_GIORNO = 3                       # oltre, serve una persona: un rimedio che non rimedia non va ripetuto all'infinito
BISCOTTO = "takit_sessione"
SESSIONE_ORE = 12
TENTATIVI = 5               # password sbagliate, dallo stesso indirizzo, prima della pausa
CONTROLLI_INSIEME = 4       # password controllate nello stesso momento: ogni controllo occupa memoria e processore
PAUSA_SECONDI = 300
# I file che l'amministratore carica dalla pagina (per esempio il pacchetto di TAK Server da tak.gov).
# Li riceve il servizio web, in una cartella sua; chi lavora li ricontrolla e li mette al sicuro tra i dati.
CARICATI = ("servizio", "caricati")
PACCHETTI = ("pacchetti.json",)
RE_NOME_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
RE_FILE_CARICATO = re.compile(r"^[0-9a-f]{16}\.dato$")
RE_SHA256 = re.compile(r"^[0-9a-f]{64}$")
PEZZO = 1 << 20
PEZZO_DATO = 64 << 10       # quanto si scrive alla volta verso il browser, quando gli si da' un file
ATTESA_SISTEMA = 90 * 60        # installare un modulo puo' voler dire costruire delle immagini: molto piu' di un pulsante normale
DENTRO_MASSIMO = 20 * (1 << 30)     # un pacchetto che si apre in piu' di 20 GB non e' un pacchetto
PASSWORD_MINIMA = 12        # la password la sceglie l'amministratore: almeno cosi' lunga
PAROLE_OVVIE = ("password", "takit", "soccorso", "cnsas", "admin", "12345", "qwerty")

# I file che un'azione lascia all'amministratore (per esempio un certificato). Li scrive chi lavora, in una
# cartella che il servizio web puo' solo leggere; si scaricano una volta sola e poi spariscono.
CONSEGNE = ("pubblico", "consegne")
PREPARAZIONE = ("preparazione",)         # dove l'azione scrive il file: ci entra solo l'amministratore del server
RITIRATE = ("servizio", "ritirate")      # i gettoni gia' usati: li segna il servizio web, nella sua cartella
RE_GETTONE = re.compile(r"^[0-9a-f]{32}$")
CONSEGNA_MAX = controlla.MB_MASSIMI << 20     # il file piu' grande che si da' (un backup): si da' a pezzi, dal disco
CAMPO_MAX = 128                          # caratteri di quello che l'amministratore scrive in un campo
RE_CAMPO = re.compile(r"^[\x20-\x7e]{1,%d}$" % CAMPO_MAX)      # una riga, caratteri della tastiera senza accenti
# I campi che restano scritti (finiscono, per esempio, dentro un certificato): solo quello che ogni programma legge uguale
RE_TESTO = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9 .-]{0,62}[A-Za-z0-9.])?$")
RE_NOME_SENZA_SPAZI = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{4,39}$")
RE_CAMPO_UTENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{3,63}$")   # il campo "utente" (formato 7): un nome come li fa il portale
RE_CAMPO_RIGA = re.compile(r"^[\x21-\x7e]{1,%d}$" % CAMPO_MAX)       # il campo "riga" (formato 7): senza spazi e senza accenti
# Il campo "certificato" (formato 10): la pagina lo manda gia' ridotto ai base64 dei certificati, separati da una
# virgola. E' l'unico campo che puo' essere piu' lungo di CAMPO_MAX: fino a dieci certificati, ognuno di al massimo 8 KB.
CERTIFICATI_MAX = 16384
CERTIFICATI_PER_CAMPO = 10
RE_CAMPO_CERTIFICATI = re.compile(r"^[A-Za-z0-9+/]+={0,2}(?:,[A-Za-z0-9+/]+={0,2}){0,%d}$" % (CERTIFICATI_PER_CAMPO - 1))
# Il campo "canali" (formato 10): ogni canale come lo scrive il TAK Server, come per il certificato di un programma
RE_CANALE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,62}$")
CANALI_PER_CAMPO = 10
RE_PAESE = re.compile(r"^[A-Z]{2}$")

RE_LAVORO = re.compile(r"^[0-9a-f]{16}$")
# (2.8.0) Il connettore per Claude (modulo "assistente"): gira senza privilegi e lascia le sue richieste di pulsanti in
# <lavoro>/assistente/richieste; il comando "assistente" della console, da amministratore del server, le ricontrolla
# contro l'elenco del modulo (moduli/assistente/pulsanti.json: solo pulsanti di lettura) e le mette in coda come se
# fossero premute dalla pagina. I file che quei pulsanti producono vanno in <lavoro>/assistente/consegne, che il
# connettore legge, invece che alla pagina.
ASSISTENTE_RICHIESTE = ("assistente", "richieste")
ASSISTENTE_CONSEGNE = ("assistente", "consegne")
ASSISTENTE_CONTO = ("assistente", "conto.json")
PULSANTI_DELL_ASSISTENTE = os.path.join(RADICE_STACK, "moduli", "assistente", "pulsanti.json")
GRUPPO_DELL_ASSISTENTE = "takit-assistente"
RE_RICHIESTA_ASSISTENTE = re.compile(r"^[0-9]{15}-([0-9a-f]{16})\.json$")
ASSISTENTE_ALL_ORA = 30              # pulsanti all'ora che il connettore puo' chiedere
ASSISTENTE_CONSEGNA_MAX = 20 << 20
ASSISTENTE_CONSEGNA_ORE = 24
PREFISSO_ASSISTENTE = "claude."
RE_UTENTE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,63}$")

ESITI_TENUTI = 40
LAVORO_MAX = 32768          # una richiesta piu' grande di cosi' non e' una richiesta (ci sta un campo "certificato")
SENZA_ATTESA = ("stato", "consegna")   # lavori di servizio: non occupano la console


# --------------------------------------------------------------------------
# Lo stato: quello che la pagina mostra, costruito dalle schede
# --------------------------------------------------------------------------



def elenco_esiti(imp: Impianto) -> List[dict]:
    """Le ultime cose fatte, dalla piu' recente, senza il testo lungo."""
    esiti = []
    try:
        nomi = sorted(os.listdir(imp.p(*ESITI)), reverse=True)
    except OSError:
        nomi = []
    for n in nomi[:ESITI_TENUTI]:
        e = leggi_json(imp.p(*ESITI, n))
        if isinstance(e, dict) and not passaggio_del_giro(e):
            e.pop("uscita", None)
            e["modulo"] = MODULI_DI_PRIMA.get(e.get("modulo"), e.get("modulo"))
            esiti.append(e)
    return esiti


def _indirizzo(imp: Impianto, mid: str, m: dict, i: dict) -> dict:
    """Un indirizzo della scheda di un modulo, per la pagina. Per un sottodominio anche il nome di fabbrica ("valore"),
    il nome di adesso ("nome", diverso se rinominato), se si puo' cambiare e, se no, perche'; "pagina" se l'ingresso
    lo pubblica come pagina (gli altri nomi servono per il certificato, o non hanno ancora la loro porta)."""
    voce = {"tipo": i["tipo"], "accesso": i["accesso"]}
    if i["tipo"] in ("sottodominio", "sottodomini"):       # "sottodomini": meshtastic-*.dominio, uno per voce
        nome = nome_della_pagina(imp, mid, i["valore"]) if i["tipo"] == "sottodominio" else i["valore"]
        chiave = f"{mid}/{i['valore']}"
        voce.update(mostra=f"{nome}.{imp.dominio}" if imp.dominio else f"{nome}.(dominio da scegliere)",
                    valore=i["valore"], nome=nome, cambiabile=chiave in NOMI_CHE_SI_CAMBIANO,
                    perche_fisso=PERCHE_FISSI.get(chiave, ""),
                    pagina=(i["tipo"] == "sottodominio" and controlla.almeno(m, 3) and bool(i.get("porta_locale"))
                            and i["accesso"] != "certificato"))
    else:
        voce["mostra"] = f"porta {i['valore']}"
    return voce


def _apri(imp: Impianto, m: dict) -> Optional[dict]:
    pagina = m.get("pagina") if controlla.almeno(m, 2) else None
    if not isinstance(pagina, dict):
        return None
    if "indirizzo" in pagina:
        return {"nome": pagina["nome"], "url": pagina["indirizzo"]}
    if not imp.dominio:
        return None
    base = f"https://{nome_della_pagina(imp, m['id'], pagina['sottodominio'])}.{imp.dominio}"
    voce = {"nome": pagina["nome"], "url": base + "/"}
    # dal formato 17: altri pulsanti "Apri" verso percorsi della stessa pagina (la gestione di un programma)
    if controlla.almeno(m, 18) and isinstance(pagina.get("altre"), list):
        voce["altre"] = [{"nome": a["nome"], "url": base + a["percorso"]} for a in pagina["altre"]
                         if isinstance(a, dict) and isinstance(a.get("nome"), str) and isinstance(a.get("percorso"), str)]
    return voce


def chiede_di(m: dict, a: dict) -> List[dict]:
    """I campi che un'azione chiede all'amministratore. Solo dal formato 4: prima la voce non esiste."""
    return list(a.get("chiede") or []) if controlla.almeno(m, 4) else []


def ogni_notte(m: dict, a: dict) -> bool:
    """Il pulsante lo preme anche lo stack, da solo, ogni notte (formato 4 delle schede)."""
    return controlla.almeno(m, 4) and a.get("ogni_notte") is True


def consegna_di(m: dict, a: dict, dominio: str = "") -> Optional[dict]:
    """Il file che un'azione lascia da scaricare, se ne lascia uno. Dal formato 10 nel nome c'e' anche il dominio; dal
    formato 11 il file puo' essere piu' grande dei soliti 64 MB, e nel nome un "*" e' la parte che sceglie il pulsante."""
    c = a.get("consegna") if controlla.almeno(m, 4) else None
    if not isinstance(c, dict):
        return None
    voce = {k: c[k] for k in ("nome", "descrizione", "minuti")}
    if controlla.almeno(m, 10):
        voce["nome"] = voce["nome"].replace("{dominio}", dominio or "questo-server")
    voce["massimo_mb"] = c.get("massimo_mb", controlla.CONSEGNA_MB) if controlla.almeno(m, 11) else controlla.CONSEGNA_MB
    # dal formato 15 il file si puo' lasciare anche quando il pulsante finisce con un errore (il collaudo non passato)
    if controlla.almeno(m, 15) and c.get("sempre") is True:
        voce["sempre"] = True
    return voce


def nome_scelto(modello: str, scritto: str) -> str:
    """Il nome del file da scaricare quando la scheda ne lascia scegliere una parte al pulsante ("*", formato 11):
    quello che il pulsante ha scritto, se rispetta il modello, oppure ""."""
    prima, _, dopo = modello.partition("*")
    parte = scritto[len(prima):len(scritto) - len(dopo)] if len(scritto) > len(prima) + len(dopo) else ""
    buono = (scritto.startswith(prima) and scritto.endswith(dopo) and controlla.RE_PARTE_SCELTA.match(parte)
             and RE_NOME_FILE.match(scritto))
    return scritto if buono else ""


def riceve_di(m: dict, a: dict) -> Optional[dict]:
    """Il file che un pulsante riceve dal computer di chi amministra (formato 11), se ne riceve uno."""
    r = a.get("riceve") if controlla.almeno(m, 11) else None
    return {k: r[k] for k in controlla.CHIAVI_RICEVE} if isinstance(r, dict) else None


TIPI_SEGRETI = ("password-nuova", "password")     # i campi che non compaiono mai in un risultato


def difetto_del_campo(tipo: str, valore) -> str:
    """Perche' quello che l'amministratore ha scritto in un campo non va bene, oppure ""."""
    if not isinstance(valore, str) or not valore:
        return "manca"
    if tipo == "password-nuova":
        if len(valore) > CAMPO_MAX:
            return f"deve avere al massimo {CAMPO_MAX} caratteri"
        if not RE_CAMPO.match(valore):
            # un file protetto da password viene aperto da programmi diversi: le lettere accentate non le
            # leggono tutti allo stesso modo, e una password "giusta" risulterebbe sbagliata
            return "può contenere solo lettere senza accento, cifre, spazi e segni della tastiera"
        return password_debole(valore)
    if tipo == "password":
        # una password che esiste gia': la si prende com'e', anche con lettere accentate. Sta su una riga sola
        # (ai file dei moduli i campi arrivano uno per riga) e non e' piu' lunga degli altri campi.
        if len(valore) > CAMPO_MAX:
            return f"deve avere al massimo {CAMPO_MAX} caratteri"
        return "" if all(c.isprintable() for c in valore) else "non può contenere caratteri che non si vedono"
    if tipo == "utente":
        return "" if RE_CAMPO_UTENTE.match(valore) else \
            "deve essere un nome utente: da 4 a 64 caratteri tra lettere senza accento, cifre, punto, trattino e trattino basso"
    if tipo == "email":
        return "" if RE_EMAIL.match(valore) else "deve essere un indirizzo email"
    if tipo == "indirizzi":
        pezzi = [x for x in re.split(r"[,;\s]+", valore) if x]
        return "" if len(valore) <= CAMPO_MAX and 1 <= len(pezzi) <= 10 and all(RE_EMAIL.match(x) for x in pezzi) else \
            "devono essere da uno a dieci indirizzi email, separati da una virgola"
    if tipo == "riga":
        return "" if RE_CAMPO_RIGA.match(valore) else "deve essere scritto di seguito, senza spazi e senza lettere accentate"
    if tipo == "testo":
        return "" if RE_TESTO.match(valore) and "  " not in valore else \
            "può contenere solo lettere senza accento, cifre, spazi, punto e trattino (al massimo 64 caratteri)"
    if tipo == "nome":
        return "" if RE_NOME_SENZA_SPAZI.match(valore) else \
            "deve essere un nome senza spazi, da 5 a 40 caratteri: lettere senza accento, cifre e trattini"
    if tipo == "paese":
        return "" if RE_PAESE.match(valore) else "deve essere la sigla di due lettere maiuscole del paese (per l'Italia: IT)"
    if tipo == "certificato":
        return difetto_dei_certificati(valore)
    if tipo == "canali":
        pezzi = [x.strip() for x in valore.split(",")]
        if len(valore) > CAMPO_MAX or not 1 <= len(pezzi) <= CANALI_PER_CAMPO or not all(RE_CANALE.match(x) for x in pezzi):
            return ("devono essere da uno a dieci canali separati da una virgola, scritti come nel TAK Server: lettere "
                    "senza accento, cifre, spazi, punti e trattini")
        if len({x.lower() for x in pezzi}) != len(pezzi):
            return "un canale è ripetuto"
        return ""
    return "tipo di campo non riconosciuto"


def difetto_dei_certificati(valore: str) -> str:
    """Il campo "certificato": da uno a dieci certificati, come li manda la pagina (base64 separati da virgole). Qui
    si guarda solo che siano davvero certificati scritti per intero; che cosa sono lo dice il file del pulsante."""
    rovinato = "uno dei certificati non è leggibile: incollarlo di nuovo per intero, da -----BEGIN CERTIFICATE----- a -----END CERTIFICATE-----"
    if len(valore) > CERTIFICATI_MAX or not RE_CAMPO_CERTIFICATI.match(valore):
        return ("deve contenere da uno a dieci certificati: il testo da -----BEGIN CERTIFICATE----- a "
                "-----END CERTIFICATE-----, incollato o preso dal file")
    for pezzo in valore.split(","):
        try:
            der = base64.b64decode(pezzo, validate=True)
        except ValueError:
            return rovinato
        # un certificato e' una SEQUENCE di DER: comincia con 0x30 ed e' lungo quanto dice la sua testata
        if not 100 <= len(der) <= 8192 or der[0] != 0x30 or not _lunghezza_der_giusta(der):
            return rovinato
    return ""


def _lunghezza_der_giusta(der: bytes) -> bool:
    if len(der) < 2:
        return False
    primo = der[1]
    if primo < 0x80:
        return 2 + primo == len(der)
    quanti = primo & 0x7F
    if not 1 <= quanti <= 2 or len(der) < 2 + quanti:
        return False
    return 2 + quanti + int.from_bytes(der[2:2 + quanti], "big") == len(der)


def difetto_dei_campi(chiede: List[dict], campi) -> str:
    """Controlla che i campi arrivati siano proprio quelli che l'azione chiede, e scritti bene."""
    if not chiede:
        return "" if not campi else "questo pulsante non richiede dati"
    if not isinstance(campi, dict) or set(campi) != {c["id"] for c in chiede}:
        return "campi mancanti o in eccesso: ricaricare la pagina"
    for c in chiede:
        difetto = difetto_del_campo(c["tipo"], campi[c["id"]])
        if difetto:
            return f"{c['nome']}: {difetto}"
    # i campi di tipo "nome" danno il nome a cose diverse: due uguali sarebbero la stessa cosa
    visti: Dict[str, str] = {}
    for c in chiede:
        if c["tipo"] == "nome":
            v = campi[c["id"]].lower()
            if v in visti:
                return f"{c['nome']}: deve essere diverso da \"{visti[v]}\""
            visti[v] = c["nome"]
    return ""


def gruppo_del_servizio(imp: Impianto) -> int:
    """Il gruppo del servizio web: e' quello della cartella dove scrive lui. -1 se non si riesce a saperlo."""
    try:
        return os.stat(imp.p("servizio")).st_gid
    except OSError:
        return -1


def _solo_per_il_servizio(imp: Impianto, percorso: str, modo: int) -> None:
    """Un file o una cartella che deve leggere il servizio web e nessun altro utente del server."""
    os.chmod(percorso, modo)
    try:
        os.chown(percorso, -1, gruppo_del_servizio(imp))
    except OSError:
        pass


def consegne_presenti(imp: Impianto) -> Dict[str, dict]:
    """I file in attesa di essere scaricati: gettone -> quello che se ne sa."""
    presenti: Dict[str, dict] = {}
    try:
        nomi = os.listdir(imp.p(*CONSEGNE))
    except OSError:
        return presenti
    for n in nomi:
        if n.endswith(".json") and RE_GETTONE.match(n[:-5]):
            d = leggi_json(imp.p(*CONSEGNE, n))
            if isinstance(d, dict) and isinstance(d.get("nome"), str) and isinstance(d.get("scade"), int):
                presenti[n[:-5]] = d
    return presenti


def togli_consegna(imp: Impianto, gettone: str) -> None:
    if RE_GETTONE.match(gettone or ""):
        togli(imp.p(*CONSEGNE, gettone + ".dato"))
        togli(imp.p(*CONSEGNE, gettone + ".json"))


def pulisci_consegne(imp: Impianto) -> None:
    """Toglie i file scaduti e quelli rimasti a meta'. Lo fa chi lavora, a ogni giro."""
    presenti = consegne_presenti(imp)
    for gettone, d in presenti.items():
        if d["scade"] < time.time():
            togli_consegna(imp, gettone)
    try:
        for n in os.listdir(imp.p(*CONSEGNE)):
            if not (n.endswith((".dato", ".json")) and n[:-5] in presenti):
                togli(imp.p(*CONSEGNE, n))
    except OSError:
        pass
    try:        # quello che un'azione interrotta ha lasciato a meta'
        for n in os.listdir(imp.p(*PREPARAZIONE)):
            if time.time() - os.lstat(imp.p(*PREPARAZIONE, n)).st_mtime > ATTESA_SISTEMA:
                togli(imp.p(*PREPARAZIONE, n))
    except OSError:
        pass


def pubblica_consegna(imp: Impianto, preparato: str, regole: dict, mid: str, aid: str, lid: str) -> Tuple[Optional[dict], str]:
    """Mette il file lasciato da un'azione dove il servizio web lo puo' dare, una volta, all'amministratore.

    Restituisce (quello che se ne sa, "") oppure (None, perche' no)."""
    try:
        st = os.lstat(preparato)
    except OSError:
        return None, "l'azione è terminata senza produrre il file previsto"
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        return None, "l'azione ha prodotto qualcosa che non è un file normale"
    massimo = regole.get("massimo_mb", controlla.CONSEGNA_MB)
    if not 0 < st.st_size <= min(massimo << 20, CONSEGNA_MAX):
        return None, f"il file prodotto dall'azione è vuoto o supera {massimo} MB"
    cartella = imp.p(*CONSEGNE)
    os.makedirs(cartella, mode=0o750, exist_ok=True)
    _solo_per_il_servizio(imp, cartella, 0o750)
    for gettone, d in consegne_presenti(imp).items():      # ne resta una sola per pulsante: l'ultima
        if d.get("modulo") == mid and d.get("azione") == aid:
            togli_consegna(imp, gettone)
    gettone = secrets.token_hex(16)
    arrivo = os.path.join(cartella, gettone + ".dato")
    try:
        shutil.move(preparato, arrivo)
    except OSError:
        return None, "impossibile preparare il file per il download"
    _solo_per_il_servizio(imp, arrivo, 0o640)
    voce = {"gettone": gettone, "nome": regole["nome"], "byte": st.st_size, "scade": int(time.time()) + regole["minuti"] * 60,
            "modulo": mid, "azione": aid, "lavoro": lid}
    scrivi_json(os.path.join(cartella, gettone + ".json"), voce, 0o640)
    _solo_per_il_servizio(imp, os.path.join(cartella, gettone + ".json"), 0o640)
    return voce, ""


def genera_stato(imp: Impianto) -> dict:
    s = carica_stack(imp)
    errori = list(s.errori)
    profilo = s.profili.get(imp.profilo)
    if profilo is None and not errori:
        errori.append(f"il profilo '{imp.profilo}' scritto nel file dell'impianto non esiste")
    esiti = elenco_esiti(imp)
    misure = {} if errori else salute.misura_tutti(s, imp)
    installati, presenti = leggi_installati(imp), leggi_segreti(imp)
    trovati = leggi_json(imp.p(*aggiornamenti.FILE)) or {}
    caricati = leggi_json(imp.p(*PACCHETTI)) or {}

    def pacchetto(mid: str, m: dict) -> Optional[dict]:
        """Il file che questo modulo aspetta dall'amministratore, e quello caricato, se c'e'."""
        if not controlla.almeno(m, 3) or not isinstance(m.get("pacchetto"), dict):
            return None
        p = m["pacchetto"]
        return {"nome": p["nome"], "descrizione": p["descrizione"], "prefisso": p["prefisso"], "estensione": p["estensione"],
                "massimo_mb": p["massimo_mb"], "caricato": caricati.get(mid) if isinstance(caricati.get(mid), dict) else None}

    def versione(mid: str, m: dict) -> Optional[dict]:
        """La versione in uso e, se l'ultimo controllo l'ha trovata, quella nuova."""
        if not aggiornamenti.con_versione(m):
            return None
        attuale, voce = aggiornamenti.installata(imp, mid, m), (trovati.get("moduli") or {}).get(mid) or {}
        ultima = voce.get("ultima") if isinstance(voce.get("ultima"), str) else ""
        nuova = bool(ultima) and aggiornamenti.piu_nuova(ultima, attuale)
        return {"installata": attuale, "ultima": ultima, "nuova": nuova,
                "provata": str(m["versione"].get("provata") or ""),
                # (23/11/2026) se la versione nuova si puo' installare: il controllo di compatibilita' (o la prova su
                # una copia), o la scheda che la da' gia' come provata. Si installano solo quelle compatibili.
                "compatibilita": aggiornamenti.compatibilita(imp, mid, m, ultima, s.cartella_di[mid]) if nuova else None,
                # (2.12.0) che cosa cambia nella versione nuova, da leggere prima di aggiornare: None se non si sa
                "novita": novita_di_un_modulo(aggiornamenti.novita_del_modulo(imp, mid, ultima, voce)) if nuova else None,
                "si_prova": bool(m["versione"].get("prova")),
                # la prova su una copia (solo a mano): quanta memoria e quanto tempo, per dirlo prima di premere
                "a_fondo": a_fondo_di(m),
                "controllato": int(trovati.get("quando") or 0), "errore": str(voce.get("errore") or "")}

    def sistema(mid: str, m: dict) -> Optional[dict]:
        """Per i moduli che si installano da qui: a che punto sono e che cosa manca per installarli."""
        if not ha_servizi(m):
            return None
        voce, date = installati.get(mid) or {}, risposte_del_modulo(imp, mid)
        domande = [dict({k: c.get(k, "") for k in ("id", "nome", "descrizione", "tipo", "esempio")},
                        risposta=date.get(c["id"], "")) for c in domande_di(m)]
        # i file con cui si installa, cambiati da un aggiornamento dello stack dopo l'ultima installazione (alfa.29):
        # finche' non si rifa' l'installazione il modulo gira come prima. Per un modulo spento no: "Riaccendi" la rifa'
        cambiati = (servizi_cambiati(voce.get("servizi"), impronte_dei_servizi(s.cartella_di[mid]))
                    if voce.get("acceso") else [])
        # i dati che un modulo aggiuntivo disinstallato ha lasciato (alfa.33): si possono cancellare dalla sua pagina
        rimasti, cartella = 0, os.path.join(imp.dati, mid)
        if not voce and classe_del_modulo(s, imp, mid) == "aggiuntivo" and os.path.isdir(cartella) and not os.path.islink(cartella):
            byte, quanti = misura_della_cartella(cartella)
            rimasti = max(1, byte) if quanti else 0          # una cartella vuota non e' un dato rimasto
        return {"installato": bool(voce), "acceso": bool(voce.get("acceso")), "quando": int(voce.get("quando") or 0),
                "dati_rimasti": rimasti,
                "da_rifare": cambiati[:12], "da_rifare_quanti": len(cambiati),
                "domande": domande, "senza_risposta": any(not d["risposta"] for d in domande),
                "mancano": [s.moduli[x]["nome"] for x in m["richiede"]
                            if x in s.moduli and not e_installato(s.moduli[x], x, installati)],
                "segreti": [n for n in m.get("segreti_forniti", []) if not presenti.get(n)]}

    # Quante modifiche dello stack sono uscite dopo la versione di questo server, secondo l'ultimo controllo. Il
    # conto vale per la versione che c'era quando e' stato fatto: dopo "Aggiorna lo stack" non dice piu' niente, e
    # fino al controllo successivo non si mostra nulla. (Il 19/11/2026 l'avviso "e' uscita una versione nuova dello
    # stack" restava anche dopo aver aggiornato: un modulo aggiornato corregge la sua nota, lo stack non lo faceva.)
    # Un conto senza versione, scritto da uno stack di prima, non si sa a che cosa si riferisce: non si mostra.
    versione_adesso = macchina.versione_dello_stack(imp.radice)
    # (2.4.0) l'ultima risposta dei campi "canali" che la scheda dice di ricordare: la pagina la ripropone segnata
    ricordati = canali.ricordati(imp)

    def campi_di(mid: str, m: dict, a: dict) -> List[dict]:
        campi = []
        for c in chiede_di(m, a):
            campo = {k: c[k] for k in ("id", "nome", "descrizione", "tipo", "esempio") if k in c}
            if c.get("ricorda") is True and c["tipo"] == "canali":
                r = canali.ricordato(ricordati, mid, a["id"], c["id"])
                if r and not difetto_del_campo("canali", r):
                    campo["risposta"] = r
            campi.append(campo)
        return campi

    conto = trovati.get("stack") if isinstance(trovati.get("stack"), dict) else {}
    try:
        stack_nuove = max(0, int(conto.get("nuove") or 0)) if versione_adesso and conto.get("versione") == versione_adesso else 0
    except (TypeError, ValueError):
        stack_nuove = 0
    # (24/11/2026) i moduli accesi di cui la versione nuova cambia l'installazione: dopo l'aggiornamento si rifanno da
    # soli, e la pagina lo dice prima (per il TAK Server chiede conferma: i telefoni si scollegano)
    stack_cambiano = [x for x in (conto.get("cambiano") if stack_nuove and isinstance(conto.get("cambiano"), list) else [])
                      if isinstance(x, str) and x in s.moduli and (installati.get(x) or {}).get("acceso")][:20]
    # (12/12/2026) che cosa cambia nella versione nuova (le voci di docs/novita.md, lette dal controllo): la pagina lo
    # fa leggere prima che si prema "Aggiorna"
    stack_novita = novita_valide(conto.get("novita"), trovati.get("quando")) if stack_nuove else {}

    moduli = []
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        ultimo = next((e for e in esiti if e.get("modulo") == mid), None)
        famiglia, usato = classe_del_modulo(s, imp, mid), in_uso(s, imp, mid, installati)
        senza = SENZA.get(mid) if famiglia == "aggiuntivo" and not usato else None
        moduli.append({
            "id": mid, "nome": m["nome"], "descrizione": m["descrizione"], "tipo": m["tipo"], "stato": m["stato"],
            # "sistema" (fa parte dello stack), "necessario" o "aggiuntivo" (si aggiunge su richiesta, si toglie)
            "classe": famiglia,
            # c'e', su questo server? Per un modulo con i suoi servizi vuol dire installato; per un pezzo dello stack
            # di cui si puo' fare a meno (posta, backup) vuol dire impostato e non spento
            "in_uso": usato,
            "senza": {"titolo": senza[0], "testo": senza[1]} if senza else None,
            "estensione": s.estensione_di.get(mid) or "",
            "icona": m.get("icona", "") if controlla.almeno(m, 2) else "",
            "origine": {k: m["origine"][k] for k in ("progetto", "indirizzo", "licenza", "uso")},
            "indirizzi": [_indirizzo(imp, mid, m, i) for i in m["indirizzi"]],
            "dati": [d["nome"] for d in m["dati"]], "segreti": len(m["segreti"]),
            "azioni": [{"id": a["id"], "nome": a["nome"], "descrizione": a["descrizione"],
                        "evidenza": bool(a.get("evidenza")), "conferma": a.get("conferma") or "",
                        # (formato 19) il nome corto e la riga sotto: sul telefono, le tessere in cima alla pagina
                        "scorciatoia": a["scorciatoia"] if controlla.almeno(m, 19) and isinstance(a.get("scorciatoia"), dict)
                                       else None,
                        "chiede": campi_di(mid, m, a),
                        "consegna": consegna_di(m, a, imp.dominio), "ogni_notte": ogni_notte(m, a),
                        "riceve": riceve_di(m, a),
                        # quanto puo' durare, se si e' detto (formato 9): la pagina lo dice per quelli lunghi
                        "minuti": a["minuti_massimi"] if controlla.almeno(m, 9) and isinstance(a.get("minuti_massimi"), int)
                                  else 0,
                        # lo preme anche lo stack, da solo: il rimedio della guardia, la pulizia del disco
                        "da_solo": a["id"] == (m["controllo"].get("rimedio") if controlla.almeno(m, 6) else None)
                                   or (mid, a["id"]) == ("sistema", "libera-spazio")}
                       for a in controlla.azioni_di(m)],
            "apri": _apri(imp, m),
            "ultimo": ultimo,
            "sistema": sistema(mid, m),
            "versione": versione(mid, m),
            "pacchetto": pacchetto(mid, m),
            "salute": misure.get(mid) or {"tipo": "ignoto", "testo": ""},
        })
    sorvegliato = leggi_json(imp.p(*salute.FILE))
    sorvegliato = sorvegliato if isinstance(sorvegliato, dict) else {}
    return {
        "console": VERSIONE, "generato": int(time.time()),
        "profilo": {"id": imp.profilo, "nome": profilo["nome"] if profilo else imp.profilo,
                    "stato": profilo["stato"] if profilo else ""},
        "dominio": imp.dominio, "estensioni": len(imp.estensioni),
        "accesso_diretto": {"aperto": accesso_aperto(imp) is not None, "porta": imp.porta_diretta},
        "stack": {"versione": versione_adesso, "sorgente": macchina.sorgente_dello_stack(imp.radice),
                  # quante modifiche sono uscite dopo questa versione; 0 anche quando non si e' riusciti a saperlo
                  "nuove": stack_nuove, "cambiano": stack_cambiano, "novita": stack_novita},
        "radice": imp.radice, "impianto": imp.file or "",
        "fermo": bool(errori), "errori": errori[:30], "avvisi": list(s.avvisi)[:30],
        "moduli": moduli, "esiti": esiti, "giro": giro_in_corso(imp), "giro_finito": giro_finito(imp),
        "prima_installazione": prima_installazione(imp),
        # (2.4.0) i canali del TAK Server che esistono (i gruppi "tak_" del login), letti dall'ultimo giro di guardia:
        # nei campi "canali" la pagina li fa scegliere da un elenco. Vuoto: non si sanno, si scrivono a mano
        "canali": canali.noti(imp),
        # i controlli del server fatti dall'ultimo giro di sorveglianza (vigilanza.py), e la pausa degli avvisi
        "controlli": [x for x in (sorvegliato.get("server") or []) if isinstance(x, dict) and x.get("id")][:20],
        "controllati": int(sorvegliato.get("quando") or 0),
        "pausa_avvisi": salute.pausa_fino(imp) if salute.pausa_fino(imp) > time.time() else 0,
        # la pausa messa dallo stack mentre rifa' da solo delle installazioni: non e' una cosa da fare
        "pausa_da_sola": pausa_da_sola(imp),
        # l'allarme da fuori: se e' impostato e com'e' andata la chiamata dell'ultimo giro ("suonato", "non raggiunto", "")
        "campanello": {"impostato": bool(imp.campanello and presenti.get(salute.SEGRETO_DEL_CAMPANELLO)),
                       "ultimo": str(sorvegliato.get("campanello") or "")},
        "rimedi_fermi": salute.rimedi_fermi(imp),
        # i backup si fanno, ma restano solo su questo server, o la loro chiave c'e' solo qui: tutti e due vuol dire
        # che se si perde il server si perdono anche i backup
        "backup_solo_qui": bool(backup.copie_attive(imp) and not (imp.copie or {}).get("archivio")),
        "chiave_backup": backup.chiave_da_conservare(imp),
        "backup_attivi": bool(backup.copie_attive(imp)), "posta_impostata": bool(imp.posta),
    }


def scrivi_i_nomi_dei_contenitori(imp: Impianto) -> None:
    """Chi serve la pagina legge da solo quanto lavora ogni contenitore, ma non come si chiama: glielo scrive
    qui chi lavora, che puo' chiederlo a Docker. Se Docker non risponde resta l'elenco di prima."""
    try:
        r = subprocess.run([imp.docker, "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return
    if r.returncode != 0:
        return
    nomi = {}
    for riga in r.stdout.splitlines():
        pezzi = riga.split()
        if len(pezzi) == 2 and re.match(r"^[0-9a-f]{64}$", pezzi[0]) and re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$", pezzi[1]):
            nomi[pezzi[0]] = pezzi[1]
    scrivi_json(imp.p(*macchina.CONTENITORI), nomi, 0o644)


def rifatti_da_soli(imp: Impianto) -> List[str]:
    """I moduli la cui installazione e' in coda perche' lo stack e' appena stato aggiornato (dopo_l_aggiornamento),
    compreso quello che si sta rifacendo: lo stato si scrive tra un lavoro e l'altro, prima che il successivo parta.
    La pagina, per questi, dice che si rifanno da soli invece di chiedere di premere."""
    try:
        nomi = sorted(os.listdir(imp.p(*LAVORI)))
    except OSError:
        return []
    fuori = []
    for nome in nomi:
        lavoro = leggi_lavoro(imp.p(*LAVORI, nome))
        if (lavoro and lavoro.get("utente") == UTENTE_DOPO_L_AGGIORNAMENTO and lavoro.get("azione") == "sistema-installa"
                and isinstance(lavoro.get("modulo"), str) and lavoro["modulo"] not in fuori):
            fuori.append(lavoro["modulo"])
    return fuori


def scrivi_stato(imp: Impianto) -> dict:
    stato = genera_stato(imp)
    stato["rifa_da_solo"] = rifatti_da_soli(imp)
    scrivi_json(imp.p(*STATO), stato)
    scrivi_i_nomi_dei_contenitori(imp)
    return stato


# --------------------------------------------------------------------------
# Chi lavora: prende una richiesta, ricontrolla tutto, lancia il file
# --------------------------------------------------------------------------



def leggi_lavoro(percorso: str) -> Optional[dict]:
    """Una richiesta lasciata dal servizio web: un file vero, piccolo, con dentro un oggetto."""
    try:
        fd = os.open(percorso, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > LAVORO_MAX:
            return None
        d = json.loads(os.read(fd, LAVORO_MAX).decode("utf-8"))
    except (OSError, ValueError):
        return None
    finally:
        os.close(fd)
    return d if isinstance(d, dict) else None


def salva_esito(imp: Impianto, esito: dict) -> None:
    nome = f"{int(time.time() * 1000):015d}-{esito['id']}.json"
    scrivi_json(imp.p(*ESITI, nome), esito)
    try:
        for vecchio in sorted(os.listdir(imp.p(*ESITI)), reverse=True)[ESITI_TENUTI:]:
            togli(imp.p(*ESITI, vecchio))
    except OSError:
        pass


def campo_scritto(valore: str) -> bool:
    """Un campo, comunque sia fatto, e' una riga sola di caratteri che si vedono, non piu' lunga di tanto: ai
    file dei moduli i campi arrivano uno per riga. Che cosa puo' contenere lo decide poi il suo tipo
    (difetto_del_campo): una password che esiste gia' puo' avere anche lettere accentate. Solo un campo
    "certificato" (formato 10) e' piu' lungo: una riga di base64 e virgole."""
    return ((0 < len(valore) <= CAMPO_MAX and valore.isprintable())
            or (len(valore) <= CERTIFICATI_MAX and difetto_dei_certificati(valore) == ""))


def file_del_lavoro_valido(lavoro: dict) -> bool:
    """Il file caricato che un lavoro porta con se': quello che il servizio web ha ricevuto, con la sua impronta."""
    return (all(isinstance(lavoro.get(k), str) for k in ("file", "nome", "sha256"))
            and isinstance(lavoro.get("byte"), int) and not isinstance(lavoro["byte"], bool) and lavoro["byte"] > 0
            and bool(RE_FILE_CARICATO.match(lavoro["file"])) and bool(RE_NOME_FILE.match(lavoro["nome"]))
            and bool(RE_SHA256.match(lavoro["sha256"])))


def lavoro_valido(lavoro: dict) -> bool:
    if lavoro.get("tipo") == "primo-amministratore":
        # "metti ad akadmin la password scelta": non porta nessun dato (l'impronta sta nel suo file, sul server)
        return (set(lavoro) <= {"tipo", "id", "utente", "ora"} and all(isinstance(lavoro.get(k), str) for k in ("id", "utente"))
                and bool(RE_LAVORO.match(lavoro["id"])) and bool(RE_UTENTE.match(lavoro["utente"])))
    if lavoro.get("tipo") == "pacchetto":
        return (file_del_lavoro_valido(lavoro) and all(isinstance(lavoro.get(k), str) for k in ("id", "utente", "modulo"))
                and bool(RE_LAVORO.match(lavoro["id"])) and bool(RE_UTENTE.match(lavoro["utente"]))
                and bool(controlla.RE_ID.match(lavoro["modulo"])))
    if lavoro.get("tipo") == "accesso":
        return (lavoro.get("fai") == "chiudi" and all(isinstance(lavoro.get(k), str) for k in ("id", "utente"))
                and bool(RE_LAVORO.match(lavoro["id"])) and bool(RE_UTENTE.match(lavoro["utente"])))
    campi = lavoro.get("campi", {})
    if lavoro.get("tipo") == "azione" and "file" in lavoro and not file_del_lavoro_valido(lavoro):
        return False
    return (lavoro.get("tipo") == "azione"
            and all(isinstance(lavoro.get(k), str) for k in ("id", "utente", "modulo", "azione"))
            and bool(RE_LAVORO.match(lavoro["id"])) and bool(RE_UTENTE.match(lavoro["utente"]))
            and bool(controlla.RE_ID.match(lavoro["modulo"])) and bool(controlla.RE_ID.match(lavoro["azione"]))
            and lavoro.get("di_notte", False) in (True, False)
            and lavoro.get("assistente", False) in (True, False)
            and isinstance(campi, dict) and len(campi) <= controlla.CAMPI_MASSIMI
            and all(isinstance(k, str) and controlla.RE_ID.match(k) and isinstance(v, str) and campo_scritto(v)
                    for k, v in campi.items()))


def grandezza(n: int) -> str:
    return f"{n / (1 << 20):.1f} MB".replace(".", ",") if n >= 1 << 20 else f"{max(1, n // 1024)} KB"


def difetto_del_pacchetto(percorso: str, regole: dict) -> str:
    """Perche' un file caricato non va bene, oppure "". Il file viene solo letto: non si apre e non si lancia nulla."""
    if not zipfile.is_zipfile(percorso):
        return "non è un file zip"
    try:
        with zipfile.ZipFile(percorso) as z:
            voci = z.infolist()
    except (zipfile.BadZipFile, OSError):
        return "è un file zip danneggiato"
    if not voci or len(voci) > 200000:
        return "è vuoto, oppure contiene troppi file per essere un pacchetto"
    nomi = [v.filename for v in voci]
    if any(n.startswith(("/", "\\")) or "\\" in n or ".." in n.split("/") or ":" in n.split("/")[0] for n in nomi):
        return "contiene file con percorsi che escono dalla loro cartella"
    if sum(v.file_size for v in voci) > DENTRO_MASSIMO:
        return "una volta estratto sarebbe troppo grande"
    # di solito tutto sta dentro una cartella sola con il nome del pacchetto: si guarda sotto quella
    prime = {n.split("/")[0] for n in nomi}
    sotto = [n.split("/", 1)[1] for n in nomi if "/" in n] if len(prime) == 1 else nomi
    mancano = [d for d in regole.get("dentro", []) if not any(n == d or n.startswith(d if d.endswith("/") else d + "/") or n == d.rstrip("/")
                                                              for n in sotto)]
    return ("non sembra il pacchetto corretto: manca " + ", ".join(mancano)) if mancano else ""


def copia_controllata(sorgente: str, arrivo: str, lavoro: dict) -> str:
    """Copia il file caricato dalla cartella del servizio web in una dove scrive solo l'amministratore, e controlla la
    copia: grandezza e impronta devono essere quelle che il servizio web ha misurato mentre lo riceveva. Cosi' quello
    che e' stato controllato e' proprio quello che resta. Restituisce "" oppure perche' no (e allora la copia non c'e')."""
    impronta_vera, quanti = hashlib.sha256(), 0
    try:
        fd = os.open(sorgente, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as da, open(os.open(arrivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as a:
            if not stat.S_ISREG(os.fstat(da.fileno()).st_mode):
                raise OSError("non è un file")
            for pezzo in iter(lambda: da.read(PEZZO), b""):
                quanti += len(pezzo)
                if quanti > lavoro["byte"]:
                    break
                impronta_vera.update(pezzo)
                a.write(pezzo)
    except OSError:
        togli(arrivo)
        return "impossibile leggere il file caricato. Caricarlo di nuovo."
    if quanti != lavoro["byte"] or impronta_vera.hexdigest() != lavoro["sha256"]:
        togli(arrivo)
        return "il file ricevuto non corrisponde a quello inviato dalla pagina. Caricarlo di nuovo."
    return ""


def esegui_pacchetto(imp: Impianto, lavoro: dict) -> dict:
    """Mette al sicuro un file caricato dalla pagina, dopo averlo ricontrollato da capo."""
    mid, adesso = lavoro["modulo"], int(time.time())
    esito = {"id": lavoro["id"], "tipo": "pacchetto", "modulo": mid, "azione": "carica", "utente": lavoro["utente"],
             "nome": f"{mid}: Carica un file", "inizio": adesso}
    sorgente = imp.p(*CARICATI, lavoro["file"])

    def chiudi(codice: int, uscita: str) -> dict:
        togli(sorgente)
        esito.update(fine=int(time.time()), codice=codice, uscita=uscita)
        salva_esito(imp, esito)
        return esito

    s = carica_stack(imp)
    if s.errori:
        return chiudi(2, "ERRORE: le schede hanno errori: nessun file viene accettato.")
    m = s.moduli.get(mid) if mid in moduli_in_uso(s, imp) else None
    regole = m.get("pacchetto") if m and controlla.almeno(m, 3) else None
    if not isinstance(regole, dict):
        return chiudi(2, f"ERRORE: il modulo {mid} non prevede il caricamento di file.")
    esito["nome"] = f"{m['nome']}: Carica {regole['nome']}"
    nome = lavoro["nome"]
    if not (nome.startswith(regole["prefisso"]) and nome.endswith(regole["estensione"])):
        return chiudi(2, f"ERRORE: il nome del file deve iniziare con {regole['prefisso']} e finire con {regole['estensione']}")
    if lavoro["byte"] > regole["massimo_mb"] * (1 << 20):
        return chiudi(2, "ERRORE: il file è più grande del massimo previsto.")
    cartella = os.path.join(imp.dati, mid, "pacchetto")
    os.makedirs(cartella, mode=0o700, exist_ok=True)
    arrivo = os.path.join(cartella, f".arrivo-{lavoro['id']}")
    perche = copia_controllata(sorgente, arrivo, lavoro)
    if perche:
        return chiudi(2, f"ERRORE: {perche}")
    quanti = lavoro["byte"]
    difetto = difetto_del_pacchetto(arrivo, regole)
    if difetto:
        togli(arrivo)
        return chiudi(2, f"ERRORE: il file {nome} non è valido: {difetto}.")
    for vecchio in os.listdir(cartella):
        if vecchio != os.path.basename(arrivo):
            togli(os.path.join(cartella, vecchio))
    os.replace(arrivo, os.path.join(cartella, nome))
    tutti = leggi_json(imp.p(*PACCHETTI))
    tutti = tutti if isinstance(tutti, dict) else {}
    tutti[mid] = {"nome": nome, "byte": quanti, "sha256": lavoro["sha256"], "quando": int(time.time()), "utente": lavoro["utente"]}
    scrivi_json(imp.p(*PACCHETTI), tutti, 0o644)
    return chiudi(0, f"== {regole['nome']}\n  file: {nome}\n  grandezza: {grandezza(quanti)}\n  impronta sha256: {lavoro['sha256']}\n\n"
                     f"== In breve\n✔ File {nome} caricato e conservato su questo server ({grandezza(quanti)}).\n"
                     "! Confrontare l'impronta con quella pubblicata dalla fonte del download: se è diversa, il file non è quello corretto.")


def esegui_lavoro(imp: Impianto, lavoro: dict) -> Optional[dict]:
    """Esegue una richiesta e ne salva il risultato. Qui si ricontrolla tutto: della pagina non ci si fida."""
    if not lavoro_valido(lavoro):
        return None
    if lavoro["tipo"] == "primo-amministratore":
        return esegui_primo_amministratore(imp, lavoro)
    if lavoro["tipo"] == "pacchetto":
        scrivi_json(imp.p(*IN_CORSO), {"id": lavoro["id"], "nome": "Controllo del file caricato", "utente": lavoro["utente"],
                                       "inizio": int(time.time())})
        return esegui_pacchetto(imp, lavoro)
    if lavoro["tipo"] == "accesso":
        adesso = int(time.time())
        era_aperto = accesso_aperto(imp) is not None
        togli(imp.p(*ACCESSO))
        esito = {"id": lavoro["id"], "tipo": "accesso", "modulo": "", "azione": "chiudi", "utente": lavoro["utente"],
                 "nome": "Console: Disattiva l'accesso diretto", "inizio": adesso, "fine": adesso, "codice": 0,
                 "uscita": "== In breve\n" + ("✔ Accesso diretto disattivato: da ora si entra solo dal login.\n"
                                              "  Per riattivarlo serve un comando sul server."
                                              if era_aperto else "✔ L'accesso diretto era già disattivato.")}
        salva_esito(imp, esito)
        return esito
    mid, aid, utente = lavoro["modulo"], lavoro["azione"], lavoro["utente"]
    esito = {"id": lavoro["id"], "tipo": "azione", "modulo": mid, "azione": aid, "nome": f"{mid}: {aid}",
             "utente": utente, "inizio": int(time.time())}
    # chiesto dal connettore per Claude: si ricontrolla qui, contro lo stesso elenco, che sia un pulsante di lettura
    per_l_assistente = lavoro.get("assistente") is True
    if per_l_assistente:
        esito["assistente"] = True
    # il file caricato dalla pagina per un pulsante che ne riceve uno (formato 11): comunque vada, poi si toglie
    caricato = imp.p(*CARICATI, lavoro["file"]) if "file" in lavoro else ""

    def chiudi(codice: int, uscita: str) -> dict:
        if caricato:
            togli(caricato)
        esito.update(fine=int(time.time()), codice=codice, uscita=uscita)
        salva_esito(imp, esito)
        return esito

    s = carica_stack(imp)
    if s.errori:
        return chiudi(2, "ERRORE: le schede hanno errori: nessuna operazione avviata.\n  - " + "\n  - ".join(s.errori[:10]))
    if mid not in moduli_in_uso(s, imp):
        return chiudi(2, f"ERRORE: il modulo {mid} non fa parte del profilo {imp.profilo}.")
    m = s.moduli[mid]
    if aid in AZIONI_DI_SISTEMA:
        if not ha_servizi(m):
            return chiudi(2, f"ERRORE: {m['nome']} non ha servizi propri: non si installa da qui.")
        esito["nome"] = f"{m['nome']}: {AZIONI_DI_SISTEMA[aid]}"
        if aid == "sistema-disinstalla" and classe_del_modulo(s, imp, mid) != "aggiuntivo":
            return chiudi(2, f"ERRORE: {m['nome']} è un modulo necessario: si può spegnere, non disinstallare.")
        if aid in ("sistema-prova-versione", "sistema-prova-a-fondo") and not (
                aggiornamenti.con_versione(m) and m["versione"].get("prova") and e_installato(m, mid, leggi_installati(imp))
                and (aid == "sistema-prova-versione" or m["versione"]["prova"].get("a_fondo"))):
            return chiudi(2, f"ERRORE: per {m['nome']} " + ("il controllo di compatibilità" if aid == "sistema-prova-versione"
                                                              else "la prova su una copia") + " non c'è, o il modulo non è installato.")
        if aid == "sistema-cancella-dati" and (classe_del_modulo(s, imp, mid) != "aggiuntivo"
                                               or e_installato(m, mid, leggi_installati(imp))):
            return chiudi(2, f"ERRORE: si eliminano solo i dati residui di un modulo aggiuntivo disinstallato: "
                             f"{m['nome']} non lo è.")
        # le risposte alle domande dell'installazione: si ricontrollano qui e si mettono da parte, per il motore
        domande, campi = (domande_di(m) if aid in CON_RISPOSTE else []), lavoro.get("campi") or {}
        if campi or aid == "sistema-risposte":
            difetto = difetto_dei_campi(domande, campi) if domande else "questo pulsante non richiede dati"
            if difetto:
                return chiudi(2, f"ERRORE: {difetto}.")
            tutte = leggi_json(imp.p(*RISPOSTE))
            tutte = tutte if isinstance(tutte, dict) else {}
            tutte[mid] = {c["id"]: campi[c["id"]] for c in domande}
            scrivi_json(imp.p(*RISPOSTE), tutte)
        if aid == "sistema-risposte":
            righe = "".join(f"\n  {c['nome']}: {campi[c['id']]}" for c in domande)
            dopo = ("\n  Il modulo è già installato: ciò che è stato creato con i dati precedenti non cambia automaticamente. "
                    "Per applicarli, usare le sue azioni." if e_installato(m, mid, leggi_installati(imp)) else "")
            return chiudi(0, "== In breve\n✔ Dati salvati." + dopo + "\n== I dati" + righe)
        if not imp.file:
            return chiudi(2, "ERRORE: manca il file dell'impianto: il motore non può operare.")
        scrivi_json(imp.p(*IN_CORSO), {"id": esito["id"], "nome": esito["nome"], "utente": utente,
                                       "azione": str(lavoro.get("azione") or ""), "inizio": esito["inizio"]})
        # il motore e' quello che sta accanto a questa console, non uno preso dalla cartella delle schede
        comando = [sys.executable, os.path.join(RADICE_STACK, "strumenti", "motore.py"), "modulo", "--fai", aid[8:],
                   "--modulo", mid, "--impianto", imp.file]
        # di notte il motore lo sa: la prova su una copia, da sola, parte solo con il server libero
        notte = {"TAKIT_DI_NOTTE": "1"} if lavoro.get("di_notte") is True else None
        codice, uscita = lancia_e_segui(comando, RADICE_STACK, ambiente_azione(imp, mid, s.cartella_di[mid], utente, notte),
                                        imp.p(*IN_CORSO_TESTO), ATTESA_SISTEMA, nascosti=leggi_segreti(imp))
        if notte and codice == RIMANDATA:
            # stanotte non si e' potuto (server occupato, controllo che ancora non riesce): il motore l'ha contato e
            # riprova la notte dopo. Come per un pulsante di ogni notte che non aveva niente da fare, non resta un
            # risultato: altrimenti le "Ultime operazioni" si riempiono di notti rimandate, con un'email per ognuna
            esito.update(fine=int(time.time()), codice=0, uscita="")
            return esito
        return chiudi(codice, nascondi_segreti(uscita, leggi_segreti(imp)))
    a = next((x for x in controlla.azioni_di(m) if x["id"] == aid), None)
    if a is None:
        return chiudi(2, f"ERRORE: la scheda del modulo {mid} non ha l'azione {aid}.")
    esito["nome"] = f"{m['nome']}: {a['nome']}"
    if per_l_assistente:
        perche = difetto_per_l_assistente(m, a, mid, aid)
        if perche:
            return chiudi(2, f"ERRORE: {perche}.")
    cartella = s.cartella_di[mid]
    percorso, perche = file_sicuro(cartella, a["file"])
    if perche:
        return chiudi(2, f"ERRORE: {perche}.")
    # quello che l'amministratore ha scritto nei campi: si ricontrolla qui; le password non finiscono in nessun risultato
    chiede, campi = chiede_di(m, a), lavoro.get("campi") or {}
    difetto = difetto_dei_campi(chiede, campi)
    if difetto:
        return chiudi(2, f"ERRORE: {difetto}.")
    # il giro di notte preme solo i pulsanti che la scheda gli affida
    di_notte = lavoro.get("di_notte") is True
    if di_notte and not ogni_notte(m, a):
        return chiudi(2, f"ERRORE: l'azione {aid} non è tra quelle che lo stack esegue automaticamente.")
    # il file che il pulsante riceve: nome e grandezza come dice la scheda, e la copia e' quella che la pagina ha mandato
    riceve = riceve_di(m, a)
    if riceve and not caricato:
        return chiudi(2, f"ERRORE: questo pulsante richiede un file ({riceve['nome']}): sceglierlo dalla pagina.")
    if caricato and not riceve:
        return chiudi(2, "ERRORE: questo pulsante non prevede file.")
    if riceve and not (lavoro["nome"].startswith(riceve["prefisso"]) and lavoro["nome"].endswith(riceve["estensione"])):
        return chiudi(2, f"ERRORE: il nome del file deve iniziare con {riceve['prefisso']} e finire con {riceve['estensione']}.")
    if riceve and lavoro["byte"] > riceve["massimo_mb"] << 20:
        return chiudi(2, f"ERRORE: il file è più grande di {riceve['massimo_mb']} MB.")
    ingresso = ("".join(campi[c["id"]] + "\n" for c in chiede)).encode("utf-8") if chiede else None
    nascosti = dict(leggi_segreti(imp))
    nascosti.update({f"campo {c['id']}": campi[c["id"]] for c in chiede if c["tipo"] in TIPI_SEGRETI})
    in_piu, regole, preparato = ({"TAKIT_DI_NOTTE": "1"} if di_notte else {}), consegna_di(m, a, imp.dominio), ""
    in_piu["TAKIT_INTERFACCE_PRONTE"] = " ".join(interfacce_pronte(s, imp))
    scelta, arrivato = "", ""
    scrivi_json(imp.p(*IN_CORSO), {"id": esito["id"], "nome": esito["nome"], "utente": utente,
                                   "azione": str(lavoro.get("azione") or ""), "inizio": esito["inizio"]})
    if regole or riceve:
        os.makedirs(imp.p(*PREPARAZIONE), mode=0o700, exist_ok=True)
        os.chmod(imp.p(*PREPARAZIONE), 0o700)
    if riceve:
        arrivato = imp.p(*PREPARAZIONE, esito["id"] + ".caricato")
        togli(arrivato)
        perche = copia_controllata(caricato, arrivato, lavoro)
        if perche:
            return chiudi(2, f"ERRORE: {perche}")
        togli(caricato)         # la copia c'e': quello del servizio web non serve piu', e il disco si libera subito
        in_piu.update(TAKIT_FILE=arrivato, TAKIT_FILE_NOME=lavoro["nome"])
    if regole:
        preparato = imp.p(*PREPARAZIONE, esito["id"] + ".dato")
        togli(preparato)
        in_piu["TAKIT_CONSEGNA"] = preparato
        if "*" in regole["nome"]:
            # una parte del nome la sceglie il pulsante: scrive il nome intero in questo file
            scelta = imp.p(*PREPARAZIONE, esito["id"] + ".nome")
            togli(scelta)
            in_piu["TAKIT_CONSEGNA_NOME"] = scelta
    # dal formato 9 un pulsante lungo (rimettere un backup) puo' lavorare fino a 90 minuti, come un'installazione
    attesa = a["minuti_massimi"] * 60 if controlla.almeno(m, 9) and isinstance(a.get("minuti_massimi"), int) else ATTESA_SCRIPT
    try:
        codice, uscita = lancia_e_segui(["/bin/bash", percorso] + list(a["argomenti"]), cartella,
                                        ambiente_azione(imp, mid, cartella, utente, in_piu), imp.p(*IN_CORSO_TESTO),
                                        attesa=min(attesa, ATTESA_SISTEMA), ingresso=ingresso, nascosti=nascosti)
    finally:
        if arrivato:        # quello che il pulsante non ha messo al suo posto non resta
            togli(arrivato)
    # i segreti si rileggono: un pulsante puo' averne cambiati (un ripristino rimette quelli del backup)
    nascosti.update({f"dopo {n}": v for n, v in leggi_segreti(imp).items()})
    uscita = nascondi_segreti(uscita, nascosti)
    if codice == 0:
        # (2.4.0) i campi "canali" che la scheda dice di ricordare: riuscito il pulsante, quelli sono i canali di adesso
        try:
            canali.ricorda(imp, mid, aid, {c["id"]: campi[c["id"]] for c in chiede
                                           if c.get("ricorda") is True and c["tipo"] == "canali"})
        except OSError:
            pass
    if di_notte and codice == 0 and not uscita.strip():
        # di notte un pulsante che non aveva niente da fare non dice niente, e non lascia un risultato:
        # nella console restano solo le notti in cui e' successo qualcosa
        esito.update(fine=int(time.time()), codice=0, uscita="")
        return esito
    if regole and per_l_assistente:
        # il file va al connettore, non alla pagina: in <lavoro>/assistente/consegne, letto solo da lui
        if codice == 0 or (regole.get("sempre") and os.path.isfile(preparato)):
            perche = consegna_all_assistente(imp, preparato, lavoro["id"])
            if perche:
                codice, uscita = codice or 1, uscita + f"\nERRORE: {perche}."
            else:
                esito["consegna_assistente"] = True
                uscita += f"\n✔ File consegnato al connettore per Claude (resta {ASSISTENTE_CONSEGNA_ORE} ore)."
        togli(preparato)
        if scelta:
            togli(scelta)
    elif regole:
        if codice == 0 and scelta:
            nome = nome_scelto(regole["nome"], leggi_poco(scelta))
            regole = dict(regole, nome=nome)
            if not nome:
                codice, uscita = 1, uscita + "\nERRORE: il pulsante non ha indicato il nome del file da scaricare."
        if codice == 0 or (regole.get("sempre") and not scelta and os.path.isfile(preparato)):
            voce, perche = pubblica_consegna(imp, preparato, regole, mid, aid, esito["id"])
            if voce:
                esito["consegna"] = {k: voce[k] for k in ("gettone", "nome", "byte", "scade")}
                uscita += f"\n✔ {voce['nome']} è pronto: si scarica una volta sola, entro {regole['minuti']} minuti."
            else:
                codice, uscita = codice or 1, uscita + f"\nERRORE: {perche}."
        togli(preparato)
        if scelta:
            togli(scelta)
    return chiudi(codice, uscita)


def misura_della_cartella(cartella: str, massimo: int = 20000) -> Tuple[int, int]:
    """(byte, file) di una cartella, senza seguire i collegamenti; dopo "massimo" file si ferma (e' una stima per la
    pagina: lo stato si rifa' spesso)."""
    byte, quanti = 0, 0
    for dentro, _, file in os.walk(cartella):
        for f in file:
            try:
                byte += os.lstat(os.path.join(dentro, f)).st_size
            except OSError:
                pass
            quanti += 1
            if quanti >= massimo:
                return byte, quanti
    return byte, quanti


def leggi_poco(percorso: str, quanto: int = 300) -> str:
    """L'inizio di un file scritto da un pulsante (un nome): una riga, e non tutto il file se e' grande."""
    try:
        with open(percorso, "rb") as f:
            return f.read(quanto).decode("utf-8", "replace").strip()
    except OSError:
        return ""


def in_breve(uscita: str, righe: int = 25) -> List[str]:
    """Le righe della sezione "In breve" di un risultato; se non c'e', le ultime righe scritte."""
    tutte = [r.rstrip() for r in uscita.split("\n")]
    if "== In breve" in tutte:
        dopo = tutte[tutte.index("== In breve") + 1:]
        fine = next((i for i, r in enumerate(dopo) if r.startswith("== ")), len(dopo))
        scelte = [r for r in dopo[:fine] if r.strip()]
    else:
        scelte = [r for r in tutte if r.strip() and not r.startswith("== ")][-12:]
    return [r[:300] for r in scelte[:righe]]


def lettera_per_esito(imp: Impianto, esito: dict) -> Tuple[str, str]:
    """L'email che racconta una cosa fatta dallo stack da solo: oggetto e testo. Il risultato arriva gia' senza segreti."""
    di_guardia = esito.get("utente") == UTENTE_DI_GUARDIA
    dopo_l_agg = esito.get("utente") == UTENTE_DOPO_L_AGGIORNAMENTO
    modulo, _, azione = str(esito.get("nome") or "").partition(": ")
    azione, uscita, codice = azione or modulo, str(esito.get("uscita") or ""), esito.get("codice")
    righe = in_breve(uscita)
    if codice != 0:
        come = "NON RIUSCITO"
    elif any(r.lstrip().startswith(("!", "ERRORE")) for r in righe):
        come = "da verificare"
    else:
        come = "riuscito" if di_guardia else "eseguito"
    dove = imp.dominio or "questo server"
    oggetto = (f"takit {dove}: " + ("ripristino automatico" if di_guardia else "dopo l'aggiornamento dello stack"
                                     if dopo_l_agg else "operazioni notturne") + f", {modulo}: {come}")
    quando = time.strftime("%H:%M del %d/%m/%Y", time.localtime(int(esito.get("inizio") or time.time())))
    secondi = max(0, int(esito.get("fine") or 0) - int(esito.get("inizio") or 0))
    testo = [f"Lo stack ha eseguito automaticamente \"{azione}\" ({modulo}), alle {quando}."]
    if di_guardia:
        testo.append(f"Motivo: il controllo di {modulo} non riusciva da almeno {salute.GIRI_PER_CADERE} controlli della sorveglianza, "
                     "e questo è il ripristino previsto dalla sua scheda.")
    elif dopo_l_agg:
        testo.append("Motivo: lo stack è appena stato aggiornato e ripete automaticamente l'installazione subito dopo. Questa email "
                     "arriva solo in caso di errore: il modulo funziona come prima, senza le novità. Dalla sua pagina nella console "
                     "si può riprovare con \"Aggiorna l'installazione\".")
    else:
        testo.append("Motivo: è una delle operazioni che lo stack esegue ogni notte. Questa email arriva solo quando c'è qualcosa da segnalare.")
    testo.append("Esito: " + (f"non riuscito (codice {codice})" if codice != 0 else "riuscito")
                 + f", in {secondi} " + ("secondo" if secondi == 1 else "secondi") + ".")
    testo += ["", "Risultato:"] + ([f"  {r.strip()}" for r in righe] or ["  (nessun messaggio)"]) + [""]
    if di_guardia:
        testo.append(f"Lo stack esegue un ripristino al massimo {RIMEDI_AL_GIORNO} volte al giorno per modulo. "
                     "Se non basta, lo segnala con un'altra email e si ferma.")
    if imp.dominio:
        testo.append(f"Il risultato completo è nella console: {indirizzo_della_console(imp)}")
    return oggetto, "\n".join(testo) + "\n"


def avvisa_per_posta(imp: Impianto, esito: Optional[dict]) -> None:
    """Quando lo stack fa una cosa da solo (un rimedio della guardia, un pulsante del giro di notte) e ne resta
    un risultato, lo manda anche per posta: altrimenti lo vede solo chi apre la console. Una posta che non
    parte non ferma chi lavora: come e' andato l'invio resta scritto, e lo dice il controllo della posta."""
    if (not esito or esito.get("utente") not in (UTENTE_DI_GUARDIA, UTENTE_DI_NOTTE, UTENTE_DOPO_L_AGGIORNAMENTO)
            or not imp.posta or not str(esito.get("uscita") or "").strip()):
        return
    if esito.get("utente") == UTENTE_DOPO_L_AGGIORNAMENTO and esito.get("codice") == 0:
        return                  # dopo un aggiornamento dello stack si scrive solo quello che non e' riuscito
    if esito.get("azione") in ("sistema-prova-versione", "sistema-prova-a-fondo") and esito.get("codice") == 0:
        return                  # il verdetto di una versione nuova lo scrive gia' il motore, quando cambia: non due email
    try:
        oggetto, testo = lettera_per_esito(imp, esito)
        posta.manda(imp, oggetto, testo)
    except Exception:                          # noqa: BLE001
        pass


def riparti() -> None:
    """Rilancia questo stesso programma al posto di se' stesso: stesso comando, codice riletto dal disco."""
    os.execv(sys.executable, [sys.executable] + sys.argv)


def riletto(imp: Impianto) -> Impianto:
    """Il file dell'impianto riletto dal disco. Un pulsante puo' averlo appena cambiato (la posta impostata o
    tolta, i backup accesi o spenti): lo stato che si scrive subito dopo deve dire com'e' adesso, non com'era
    quando questo programma e' partito. Se il file non si legge piu' resta quello di prima."""
    if not imp.file:
        return imp
    try:
        return leggi_impianto(imp.file)
    except (OSError, ValueError):
        return imp


def pausa_da_sola(imp: Impianto) -> bool:
    """Gli avvisi sono in pausa perche' lo stack sta rifacendo da solo delle installazioni (o ha appena finito)."""
    v = leggi_json(imp.p(*salute.PAUSA))
    return isinstance(v, dict) and v.get("chi") == PAUSA_DEI_LAVORI_DA_SOLI and salute.pausa_fino(imp) > time.time()


def trattieni_gli_avvisi(imp: Impianto, installazioni: int) -> None:
    """Mette in pausa gli avvisi per posta per il tempo delle installazioni che lo stack sta per rifare da solo. Una
    pausa gia' messa da chi amministra e piu' lunga non si tocca; una piu' corta si ricorda, per rimetterla alla fine."""
    adesso = int(time.time())
    fino = adesso + min(salute.PAUSA_MASSIMA, MINUTI_PER_INSTALLAZIONE * max(1, installazioni)) * 60
    if salute.pausa_fino(imp) >= fino:
        return
    di_prima = leggi_json(imp.p(*salute.PAUSA))
    nuova = {"fino": fino, "da": adesso, "chi": PAUSA_DEI_LAVORI_DA_SOLI}
    if isinstance(di_prima, dict) and salute.pausa_fino(imp) > adesso and di_prima.get("chi") != PAUSA_DEI_LAVORI_DA_SOLI:
        nuova["di_prima"] = {k: di_prima[k] for k in ("fino", "da") if isinstance(di_prima.get(k), int)}
    scrivi_json(imp.p(*salute.PAUSA), nuova, 0o644)


def lascia_gli_avvisi(imp: Impianto) -> None:
    """Finite le installazioni rifatte da sole, la pausa messa per loro si accorcia a pochi minuti (o torna quella di chi
    amministra, se ne aveva una che dura ancora). Una pausa di qualcun altro non si tocca."""
    v = leggi_json(imp.p(*salute.PAUSA))
    if not isinstance(v, dict) or v.get("chi") != PAUSA_DEI_LAVORI_DA_SOLI or v.get("chiusa") or rifatti_da_soli(imp):
        return
    adesso = int(time.time())
    fino = adesso + MINUTI_DOPO_L_ULTIMA * 60
    di_prima = v.get("di_prima") if isinstance(v.get("di_prima"), dict) else {}
    if int(di_prima.get("fino") or 0) > fino:
        scrivi_json(imp.p(*salute.PAUSA), di_prima, 0o644)
    elif salute.pausa_fino(imp) > fino:
        scrivi_json(imp.p(*salute.PAUSA), {"fino": fino, "da": v.get("da", adesso), "chi": PAUSA_DEI_LAVORI_DA_SOLI,
                                           "chiusa": True}, 0o644)


def rileggi_se_cambiati(imp: Impianto, s, installati: Dict[str, dict], fatti: List[str]) -> bool:
    """(12/12/2026) Una versione nuova puo' cambiare il file che il motore scrive per l'ingresso (per esempio: il login
    prende i caratteri dello stack, e l'ingresso deve pubblicarli). I file del login li riscrive gia' aggiorna.sh
    (motore.py sistema, che apposta non tocca l'ingresso); quello dell'ingresso resta della versione di prima finche'
    non si installa qualcosa. Qui, subito dopo l'aggiornamento: se la versione nuova lo scriverebbe diverso si mette in
    coda "Aggiorna gli indirizzi dei moduli", che lo riscrive e fa ripartire l'ingresso (qualche secondo senza pagine).
    Se l'ingresso si rifa' gia' da solo, ci pensa la sua installazione. Restituisce True se ha messo in coda la
    rilettura. Non deve mai fermare chi lavora."""
    if not os.path.isdir(imp.motore) or "sistema" not in s.moduli \
            or not any(a["id"] == "rileggi-indirizzi" for a in s.moduli["sistema"].get("azioni", [])):
        return False
    try:
        import motore                                  # il motore di questa versione, accanto alla console
        solo = set(installati) | {x for x in moduli_in_uso(s, imp) if s.moduli[x]["origine"]["uso"] == "interno"}
        ingresso = next((x for x in installati if x in s.moduli and "https" in s.moduli[x].get("offre", [])
                         and (installati.get(x) or {}).get("acceso")), None)
        attuale = leggi(os.path.join(imp.motore, "Caddyfile")) if ingresso and ingresso not in fatti else ""
        if not attuale or motore.caddyfile(s, imp, solo)[0] == attuale:
            return False
    except Exception:                                  # noqa: BLE001 - non deve fermare chi lavora
        return False
    metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DOPO_L_AGGIORNAMENTO,
                        "modulo": "sistema", "azione": "rileggi-indirizzi"})
    return True


def rifai_da_soli(imp: Impianto, moduli: List[str]) -> List[str]:
    """Mette in coda "Aggiorna l'installazione" di questi moduli come la premerebbe lo stack da solo
    (UTENTE_DOPO_L_AGGIORNAMENTO): la pagina li mostra tra le installazioni che si rifanno da sole, e gli avvisi per
    posta aspettano che abbiano finito. Un modulo che ha gia' la sua in coda non si rimette. Restituisce i moduli messi
    in coda. La usano l'aggiornamento dello stack e la posta (5/12/2026: login e portale la leggono quando si
    installano)."""
    gia = set(rifatti_da_soli(imp))
    fatti = [mid for mid in moduli if mid not in gia]
    if not fatti:
        return []
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    trattieni_gli_avvisi(imp, len(fatti))
    # prima lo stato, se non c'e' gia' la richiesta (dalla console c'e': la lascia chi lavora prima di ripartire): la
    # pagina vede subito quali installazioni si stanno rifacendo, anche durante la prima
    if not any(n.endswith("-stato.json") for n in os.listdir(imp.p(*LAVORI))):
        metti_in_coda(imp, {"tipo": "stato"})
    for mid in fatti:
        metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DOPO_L_AGGIORNAMENTO,
                            "modulo": mid, "azione": "sistema-installa"})
    return fatti


def dopo_l_aggiornamento(imp: Impianto, versione: str) -> List[str]:
    """(24/11/2026: "l'aggiornamento delle installazioni deve partire in automatico dopo un aggiornamento dello
    stack") Chi lavora riparte con una versione dello stack diversa da quella con cui era partito l'ultima volta: e'
    appena stato aggiornato (dalla console o con aggiorna.sh). Mette in coda, in ordine di accensione, "Aggiorna
    l'installazione" dei moduli accesi i cui file di installazione sono cambiati, e poi "Controlla gli aggiornamenti",
    che con il codice nuovo controlla anche la compatibilita' delle versioni trovate prima. La prima volta che parte
    questo codice annota soltanto la versione. Restituisce i moduli messi in coda."""
    try:
        with open(imp.p(*STACK_AL_LAVORO), encoding="utf-8") as f:
            prima = f.read().strip()
    except OSError:
        prima = None
    if not versione:
        return []
    try:
        if prima != versione:
            with open(imp.p(*STACK_AL_LAVORO) + ".nuovo", "w", encoding="utf-8") as f:
                f.write(versione + "\n")
            os.replace(imp.p(*STACK_AL_LAVORO) + ".nuovo", imp.p(*STACK_AL_LAVORO))
    except OSError:
        return []                      # senza poterlo annotare lo rifarebbe a ogni partenza: meglio non farlo
    if prima is None or prima == versione:
        return []
    s = carica_stack(imp)
    if s.errori:
        return []
    installati = leggi_installati(imp)
    fatti = [mid for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli)
             if mid in s.moduli and ha_servizi(s.moduli[mid]) and (installati.get(mid) or {}).get("acceso")
             and servizi_cambiati((installati.get(mid) or {}).get("servizi"), impronte_dei_servizi(s.cartella_di[mid]))]
    rifai_da_soli(imp, fatti)
    rileggi_se_cambiati(imp, s, installati, fatti)
    if "sistema" in s.moduli and any(a["id"] == "aggiornamenti" for a in s.moduli["sistema"].get("azioni", [])):
        metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DOPO_L_AGGIORNAMENTO,
                            "modulo": "sistema", "azione": "aggiornamenti"})
    # (2/12/2026) una macchina che passa da un relay: la versione nuova puo' aver cambiato lo script del relay o le
    # porte dei moduli. Il pulsante guarda da se' se c'e' qualcosa da fare; se non c'e', lo dice e basta.
    if imp.collegamento and "collegamento" in s.moduli and any(
            a["id"] == "aggiorna" for a in s.moduli["collegamento"].get("azioni", [])):
        metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DOPO_L_AGGIORNAMENTO,
                            "modulo": "collegamento", "azione": "aggiorna"})
    return fatti


# --------------------------------------------------------------------------
# La prima installazione: i moduli necessari si installano da soli
# --------------------------------------------------------------------------
# (4/12/2026: "l'installazione va in automatico sui moduli necessari e rimane a decisione dell'utente sui moduli
# aggiuntivi") Su un server nuovo installa.sh lascia questo file (comando "prima-installazione"); finche' c'e', chi
# lavora, quando non ha altro da fare, mette in coda l'installazione del prossimo modulo necessario. Si ferma dove
# serve chi amministra (le risposte e il pacchetto del TAK Server) e dove un'installazione non riesce: non riprova da
# solo. Quando i necessari ci sono tutti il file si toglie. Su un server installato prima il file non c'e': niente cambia.
UTENTE_PRIMA_INSTALLAZIONE = "takit-prima-installazione"
PRIMA_INSTALLAZIONE = ("prima-installazione.json",)
# (2.10.0; 29/12/2026: "deve essere tutto guidato [...] per arrivare ad un'installazione completa e funzionante") Quando
# i necessari ci sono tutti la guida continua con i passi che restano a chi amministra, fino al collaudo superato. Il
# primo file lo lascia la prima installazione quando finisce; nel secondo il servizio web segna i passi fatti e saltati:
# un passo fatto resta fatto, e a guida finita la carta non torna.
COMPLETAMENTO = ("completamento.json",)
PASSI_FINALI = ("servizio", "passi-finali.json")
# id -> si puo' saltare (o, per quelli che la console non sa verificare, segnare come fatto)
PASSI_DA_COMPLETARE = (("codice", False), ("posta", True), ("backup", True), ("chiave", True), ("archivio", True),
                       ("allarme", True), ("moduli", True), ("telefono", True), ("collaudo", False), ("accesso", False))

# (4/12/2026: "l'installazione deve essere automatica ma guidata passo passo sulle parti che richiedono
# l'intervento del futuro amministratore, la prima password per akadmin deve essere scelta durante il processo di
# installazione"; e poi: "il terminale deve chiedere la password da dare ad akadmin") Due pezzi:
#   - la password del primo amministratore del login la chiede installa.sh, nel terminale (comando "scegli-password"):
#     sul server se ne scrive solo l'impronta, nel formato con cui Authentik conserva le password (PBKDF2 di Django);
#     la mette ad akadmin l'installazione del login. In chiaro non viene scritta da nessuna parte;
#   - il resto (il pacchetto del TAK Server, i dati dei certificati) si da' dalla guida nel Riepilogo, in qualunque
#     momento, anche mentre un modulo si sta installando.
MODULO_DEL_LOGIN = "identita"
PASSWORD_SCELTA = ("primo-amministratore.json",)          # il segno che la scelta e' stata fatta, per la guida
RE_IMPRONTA_DJANGO = re.compile(r"^pbkdf2_sha256\$[0-9]{5,8}\$[A-Za-z0-9]{12,32}\$[A-Za-z0-9+/]{43}=$")


def impronta_django(password: str, giri: int = 600000) -> str:
    """L'impronta di una password come la scrive Django (e quindi Authentik): pbkdf2_sha256$giri$sale$impronta."""
    sale = "".join(secrets.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(22))
    grezza = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sale.encode("ascii"), giri)
    return f"pbkdf2_sha256${giri}${sale}${base64.b64encode(grezza).decode('ascii')}"


def file_della_scelta(imp: Impianto) -> str:
    """Dove l'impronta aspetta di essere messa ad akadmin: accanto ai segreti, la legge solo l'amministratore del
    server. Lo stesso posto lo conosce il modulo del login (servizi/primo-amministratore.sh)."""
    return os.path.join(os.path.dirname(imp.segreti), "primo-amministratore.impronta")


def esegui_primo_amministratore(imp: Impianto, lavoro: dict) -> dict:
    """La password del primo amministratore del login, scelta nel terminale: l'impronta e' gia' nel suo file; qui la si
    fa mettere ad akadmin dal modulo del login. Di solito lo fa l'installazione del login: questo lavoro serve quando
    la password viene scelta a login gia' installato, o quando akadmin non c'era ancora (nasce un paio di minuti dopo)."""
    esito = {"id": lavoro["id"], "tipo": "azione", "modulo": MODULO_DEL_LOGIN, "azione": "primo-amministratore",
             "nome": "Login unico: Imposta la password del primo amministratore", "utente": lavoro["utente"],
             "inizio": int(time.time())}

    def chiudi(codice: int, uscita: str) -> dict:
        esito.update(fine=int(time.time()), codice=codice, uscita=uscita)
        salva_esito(imp, esito)
        return esito

    s = carica_stack(imp)
    if s.errori or MODULO_DEL_LOGIN not in s.moduli:
        return chiudi(2, "ERRORE: su questo server non c'è il modulo del login.")
    if not os.path.exists(file_della_scelta(imp)):
        return chiudi(0, "== In breve\n✔ Nessuna password in attesa di essere applicata.")
    if not (leggi_installati(imp).get(MODULO_DEL_LOGIN) or {}).get("acceso"):
        return chiudi(0, "== In breve\n✔ La password verrà assegnata al primo amministratore (akadmin) appena il login sarà installato.")
    cartella = s.cartella_di[MODULO_DEL_LOGIN]
    percorso, perche = file_sicuro(cartella, "servizi/applica-password.sh")
    if perche:
        return chiudi(2, f"ERRORE: {perche}.")
    scrivi_json(imp.p(*IN_CORSO), {"id": esito["id"], "nome": esito["nome"], "utente": lavoro["utente"], "inizio": esito["inizio"]})
    try:
        codice, uscita = lancia_e_segui(["/bin/bash", percorso], cartella,
                                        ambiente_azione(imp, MODULO_DEL_LOGIN, cartella, lavoro["utente"], None),
                                        imp.p(*IN_CORSO_TESTO), attesa=ATTESA_SCRIPT, nascosti=leggi_segreti(imp))
    except OSError as e:
        return chiudi(2, f"ERRORE: impossibile avviare il programma del login: {e}")
    if codice not in (0, 3):
        # non e' andata (akadmin ha gia' una password sua, o Authentik non l'ha presa): la scelta non vale, e la
        # guida dice di rifarla. Con il 3 il login non e' ancora pronto: l'impronta resta in attesa, e si riprova da soli.
        togli(imp.p(*PASSWORD_SCELTA))
    return chiudi(0 if codice == 3 else codice, nascondi_segreti(uscita, leggi_segreti(imp)))


def necessari_da_installare(imp: Impianto, s=None) -> List[str]:
    """I moduli necessari con i loro servizi che non sono ancora installati, nell'ordine in cui vanno installati."""
    s = s or carica_stack(imp)
    if s.errori:
        return []
    installati = leggi_installati(imp)
    return [mid for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli)
            if mid in s.moduli and ha_servizi(s.moduli[mid]) and classe_del_modulo(s, imp, mid) == "necessario"
            and mid not in installati]


def che_cosa_aspetta(imp: Impianto, mid: str, m: dict) -> List[str]:
    """Che cosa deve dare chi amministra prima che questo modulo si possa installare: una voce per cosa, da leggere.
    Sono i passi della guida nel Riepilogo: dati quelli, l'installazione parte da sola."""
    passi = []
    if controlla.almeno(m, 3) and isinstance(m.get("pacchetto"), dict):
        caricati = leggi_json(imp.p(*PACCHETTI)) or {}
        if not isinstance(caricati.get(mid), dict):
            passi.append("il file da caricare (" + str(m["pacchetto"]["nome"]) + ")")
    presenti = leggi_segreti(imp)
    if [n for n in m.get("segreti_forniti", []) if not presenti.get(n)]:
        passi.append("un dato da inserire nella sua pagina")
    if domande_senza_risposta(imp, mid, m):
        passi.append("i dati richiesti dall'installazione")
    return passi


def prima_installazione(imp: Impianto) -> Optional[dict]:
    """A che punto e' la prima installazione automatica, per il Riepilogo: None se non e' (o non e' piu') in corso;
    {"ripristino": True} su un server nuovo che aspetta un backup (2.9.1: non si installa niente da solo);
    {"aspetta": modulo, "serve": [...]} dove serve chi amministra, {"fermo": modulo} dove un'installazione non e'
    riuscita, {} mentre va avanti da sola."""
    stato = leggi_json(imp.p(*PRIMA_INSTALLAZIONE))
    if not isinstance(stato, dict) or not stato.get("attiva"):
        return None
    return {k: stato[k] for k in ("ripristino", "aspetta", "serve", "fermo", "manca_password") if stato.get(k)}


def avanti_con_la_prima_installazione(imp: Impianto) -> str:
    """Mette in coda l'installazione del prossimo modulo necessario, se la prima installazione automatica e' in corso e
    niente la ferma. La chiama chi lavora quando la coda e' vuota. Restituisce il modulo messo in coda, o ""."""
    percorso = imp.p(*PRIMA_INSTALLAZIONE)
    stato = leggi_json(percorso)
    if not isinstance(stato, dict) or not stato.get("attiva"):
        return ""
    s = carica_stack(imp)
    if s.errori:
        return ""
    mancano = necessari_da_installare(imp, s)
    if stato.get("ripristino"):
        # (2.9.1) i moduli li installa "Ripristina un backup", con i segreti del backup: installarli prima, con segreti
        # nuovi, lo renderebbe impossibile. Il segno lo toglie il ripristino riuscito, o qui se i moduli ci sono tutti
        if not mancano:
            togli(percorso)
        return ""
    nuovo = {"attiva": True, "da": stato.get("da") or int(time.time())}
    riprovata = int(stato.get("riprovata") or 0)
    if riprovata:
        nuovo["riprovata"] = riprovata
    # la password scelta per akadmin quando il login non c'era ancora, o non era pronto: la mette l'installazione del
    # login; se non ci e' riuscita (akadmin nasce un paio di minuti dopo la prima accensione) si riprova da qui
    if (os.path.exists(file_della_scelta(imp)) and (leggi_installati(imp).get(MODULO_DEL_LOGIN) or {}).get("acceso")
            and riprovata < 3):
        scrivi_json(percorso, dict(stato, riprovata=riprovata + 1), 0o644)
        metti_in_coda(imp, {"tipo": "primo-amministratore", "id": secrets.token_hex(8), "utente": UTENTE_PRIMA_INSTALLAZIONE})
        return MODULO_DEL_LOGIN
    if not mancano:
        if isinstance(leggi_json(imp.p(*PASSWORD_SCELTA)), dict) and not os.path.exists(file_della_scelta(imp)):
            scrivi_json(imp.p(*COMPLETAMENTO), {"attiva": True, "da": int(time.time())}, 0o644)
            togli(percorso)             # finita: da qui in poi il server si comporta come tutti gli altri
            return ""
        # i moduli ci sono tutti, ma la password del primo amministratore non e' stata scelta: la guida resta
        nuovo["manca_password"] = True
        if nuovo != stato:
            scrivi_json(percorso, nuovo, 0o644)
        return ""
    mid = mancano[0]
    serve = che_cosa_aspetta(imp, mid, s.moduli[mid])
    ultima = next((e for e in elenco_esiti(imp) if e.get("modulo") == mid and e.get("azione") == "sistema-installa"), None)
    if serve:
        nuovo.update(aspetta=mid, serve=serve)
    elif stato.get("provato") == mid or (ultima and ultima.get("codice") != 0):
        # l'ha gia' messa in coda una volta e il modulo non c'e' (non e' riuscita, o il server si e' spento a meta'),
        # oppure l'ha provata chi amministra e non e' riuscita. Non riprova da sola: chi amministra guarda che cosa
        # e' successo e preme Installa; quando il modulo c'e', da li' si riparte.
        nuovo.update(provato=mid, fermo=mid)
    else:
        nuovo["provato"] = mid
    if nuovo != stato:
        scrivi_json(percorso, nuovo, 0o644)
    if nuovo.get("aspetta") or nuovo.get("fermo"):
        return ""
    metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_PRIMA_INSTALLAZIONE,
                        "modulo": mid, "azione": "sistema-installa"})
    return mid


def cmd_scegli_password(imp: Impianto, chiedi=None, da_file: str = "") -> int:
    """La password del primo amministratore del login (akadmin). Lo lancia installa.sh su un server nuovo, prima che
    parta l'installazione automatica; si puo' lanciare anche dopo, finche' akadmin ha ancora la password provvisoria.
    La password si scrive due volte nel terminale e non viene mostrata; sul server ne resta solo l'impronta, in un
    file che legge solo l'amministratore, finche' il login non l'ha presa. (da_file: per le prove automatiche.)"""
    if da_file:
        try:
            with open(da_file, encoding="utf-8") as f:
                password = f.read().rstrip("\n")
        except OSError as e:
            print(f"ERRORE: impossibile leggere il file della password: {e}")
            return 2
        perche = difetto_del_campo("password-nuova", password)
        if perche:
            print(f"ERRORE: la password nel file non è valida: {perche}.")
            return 1
    else:
        if chiedi is None:
            if not sys.stdin.isatty():
                print("ERRORE: questo comando va eseguito da un terminale: richiede l'impostazione di una password.")
                return 2
            chiedi = getpass.getpass
        print("== Primo amministratore del login")
        print("  L'utente è akadmin: con questo nome e la password impostata ora si entra nel login e nella console.")
        print(f"  Almeno {PASSWORD_MINIMA} caratteri, non ovvia, senza lettere accentate. Durante la digitazione non compare nulla: è normale.")
        password = ""
        for _ in range(3):
            prima = chiedi("  Password di akadmin: ")
            perche = difetto_del_campo("password-nuova", prima)
            if perche:
                print(f"  ! Password non valida: {perche}.")
                continue
            if chiedi("  Ripetila: ") != prima:
                print("  ! Le due password non coincidono.")
                continue
            password = prima
            break
        if not password:
            print("ERRORE: password non impostata. Si può impostare in seguito, rilanciando:")
            print(f"  sudo python3 {os.path.join(RADICE_STACK, 'console', 'takit_console.py')} scegli-password --impianto {imp.file}")
            return 1
    scrivi(file_della_scelta(imp), impronta_django(password) + "\n", 0o600)
    scrivi_json(imp.p(*PASSWORD_SCELTA), {"quando": int(time.time())}, 0o644)
    if (leggi_installati(imp).get(MODULO_DEL_LOGIN) or {}).get("acceso"):
        for d in (LAVORI, TMP):
            os.makedirs(imp.p(*d), exist_ok=True)
        metti_in_coda(imp, {"tipo": "primo-amministratore", "id": secrets.token_hex(8), "utente": UTENTE_PRIMA_INSTALLAZIONE})
        print("  ✔ password impostata: il login è già installato, viene assegnata ad akadmin ora (il risultato è tra le ultime")
        print("    operazioni della console). Se akadmin ha già una password propria, resta quella.")
    else:
        print("  ✔ password impostata: akadmin la riceve all'installazione del login. Sul server ne resta solo l'impronta.")
    return 0


def in_attesa_del_ripristino(imp: Impianto) -> bool:
    """Il server e' stato appena installato per rimetterci un backup, e il backup non e' ancora stato rimesso."""
    stato = leggi_json(imp.p(*PRIMA_INSTALLAZIONE))
    return isinstance(stato, dict) and bool(stato.get("attiva")) and bool(stato.get("ripristino"))


def cmd_prima_installazione(imp: Impianto, ripristino: bool = False) -> int:
    """Lo lancia installa.sh su un server nuovo: da qui i moduli necessari si installano da soli. Con "ripristino" (2.9.1)
    invece non si installa niente: i moduli li rimette "Ripristina un backup", e la guida nel Riepilogo dice come.
    Rilanciato senza, finche' non c'e' niente di installato, si torna all'installazione da zero."""
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    if leggi_installati(imp):
        print("  ! su questo server ci sono già moduli installati: la prima installazione automatica non viene avviata")
        return 0
    scrivi_json(imp.p(*PRIMA_INSTALLAZIONE), dict({"attiva": True, "da": int(time.time())},
                                                  **({"ripristino": True} if ripristino else {})), 0o644)
    metti_in_coda(imp, {"tipo": "stato"})          # sveglia chi lavora
    if ripristino:
        print("  ✔ nessun modulo viene installato: li installa il ripristino del backup. I passi sono nel Riepilogo della console")
        return 0
    print("  ✔ i moduli necessari si installano automaticamente, uno alla volta: l'avanzamento è visibile nella pagina della console")
    return 0


def cmd_lavora(imp: Impianto, sempre: bool = False) -> int:
    for d in (LAVORI, TMP, ESITI):
        os.makedirs(imp.p(*d), exist_ok=True)
    # la versione dello stack con cui questo programma e' partito: il codice che ha in memoria e' quello
    partito_con = macchina.versione_dello_stack(imp.radice)
    with open(imp.p(*BLOCCO), "w") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0    # c'e' gia' qualcuno che lavora
        try:
            dopo_l_aggiornamento(imp, partito_con)
        except Exception:                      # noqa: BLE001 - non deve fermare chi lavora
            pass
        while True:
            for nome in sorted(os.listdir(imp.p(*LAVORI))):
                percorso = imp.p(*LAVORI, nome)
                lavoro = leggi_lavoro(percorso)
                if lavoro and lavoro.get("tipo") == "consegna":     # un file e' stato scaricato: si toglie
                    togli(percorso)
                    togli_consegna(imp, str(lavoro.get("gettone") or ""))
                    pulisci_consegne(imp)
                    scrivi_stato(imp)
                    continue
                if lavoro and lavoro_valido(lavoro):
                    # prima si dice che e' in corso, poi si toglie la richiesta: la pagina non vede mai un vuoto
                    scrivi_json(imp.p(*IN_CORSO), {"id": lavoro["id"], "nome": "Sta partendo…", "utente": lavoro["utente"],
                                                   "azione": str(lavoro.get("azione") or ""), "inizio": int(time.time())})
                togli(percorso)
                if lavoro:
                    esito = esegui_lavoro(imp, lavoro)
                    # Visto il 19/11/2026 provando la pagina: "Attiva i backup" riusciva, e il Riepilogo continuava
                    # a dire "i backup sono spenti" finche' lo stato non veniva rifatto da un altro giro.
                    imp = riletto(imp)
                    avvisa_per_posta(imp, esito)
                    lascia_gli_avvisi(imp)
                if macchina.versione_dello_stack(imp.radice) != partito_con:
                    # Il lavoro appena finito ha aggiornato lo stack ("Aggiorna lo stack all'ultima versione"): sul
                    # disco ci sono schede e codice nuovi, in memoria c'e' ancora il codice di prima. Se questo
                    # programma rifacesse lo stato adesso leggerebbe le schede nuove con le regole vecchie, e
                    # potrebbe non capirle (visto sul server di prova il 19/11: "le schede hanno errori", pulsanti
                    # fermi per due minuti, dopo un aggiornamento che portava un formato nuovo). Quindi non lo
                    # rifa': lascia una richiesta di stato e cede il posto a se' stesso, riletto dal disco. Il
                    # lavoro resta segnato "in corso" finche' lo stato nuovo non c'e': la pagina non vede un vuoto.
                    try:
                        metti_in_coda(imp, {"tipo": "stato"})
                        blocco.close()
                        riparti()
                    except OSError:
                        pass                   # non e' riuscito a ripartire: va avanti come ha sempre fatto
                    return cmd_lavora(imp, sempre)
                pulisci_consegne(imp)
                scrivi_stato(imp)
                togli(imp.p(*IN_CORSO))
                togli(imp.p(*IN_CORSO_TESTO))
            if os.listdir(imp.p(*LAVORI)):
                continue
            try:
                if avanti_con_la_prima_installazione(imp):
                    continue
            except Exception:                  # noqa: BLE001 - non deve fermare chi lavora
                pass
            pulisci_consegne(imp)
            scrivi_stato(imp)
            if not sempre:
                return 0
            time.sleep(1)
            while not os.listdir(imp.p(*LAVORI)):
                time.sleep(1)


# --------------------------------------------------------------------------
# Il servizio web: mostra lo stato e mette in coda le richieste
# --------------------------------------------------------------------------
_ULTIMO_MILLESIMO = [0]


def metti_in_coda(imp: Impianto, lavoro: dict) -> None:
    """Lascia una richiesta nella coda: chi lavora la trova e la esegue, in ordine di nome. Il nome comincia con il
    millesimo di secondo, mai uguale a quello della richiesta prima da questo stesso programma: le installazioni
    messe in coda una dopo l'altra (dopo_l_aggiornamento) devono partire nell'ordine in cui ci sono state messe."""
    tipo = str(lavoro.get("tipo") or "")
    coda = tipo if tipo in SENZA_ATTESA else lavoro["id"]
    _ULTIMO_MILLESIMO[0] = max(int(time.time() * 1000), _ULTIMO_MILLESIMO[0] + 1)
    nome = f"{_ULTIMO_MILLESIMO[0]:015d}-{secrets.token_hex(3)}-{coda}.json"
    tmp = imp.p(*TMP, nome)
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(lavoro, f)
    os.replace(tmp, imp.p(*LAVORI, nome))


# Che cosa un programma di un modulo, da amministratore del server, puo' chiedere alla console (comando "chiedi"): oggi la
# rete radio, quando cambia l'elenco dei gateway e quando dalla sua pagina si preme "Aggiorna il server". Il lavoro lo
# fa chi lavora per la console, in coda con gli altri, e resta tra le operazioni con il nome di chi l'ha chiesto.
# (13/12/2026) la pagina APRS chiede i certificati delle organizzazioni nuove: li crea il pulsante del modulo, che
# non riceve campi e allinea soltanto i programmi del TAK Server alle organizzazioni di aprs2tak
SI_PUO_CHIEDERE = {("sistema", "rileggi-indirizzi"), ("sistema", "aggiornamenti"), ("aprs", "certificati")}
SI_PUO_CHIEDERE_PER_OGNI_MODULO = ("sistema-aggiorna",)


def cmd_chiedi(imp: Impianto, modulo: str, azione: str, utente: str) -> int:
    """Mette in coda un pulsante della console per conto di un modulo, come se l'avesse premuto chi e' indicato."""
    if os.geteuid() != 0 and not os.environ.get("TAKIT_PROVA_CHIEDI"):
        print("ERRORE: solo l'amministratore del server può inviare richieste alla console da qui.", file=sys.stderr)
        return 1
    if not RE_UTENTE.match(utente or ""):
        print("ERRORE: nome del richiedente non valido.", file=sys.stderr)
        return 2
    s = carica_stack(imp)
    if s.errori or modulo not in moduli_in_uso(s, imp):
        print(f"ERRORE: il modulo {modulo} non è presente su questo server.", file=sys.stderr)
        return 2
    permesso = (modulo, azione) in SI_PUO_CHIEDERE or (
        azione in SI_PUO_CHIEDERE_PER_OGNI_MODULO and e_installato(s.moduli[modulo], modulo, leggi_installati(imp)))
    if not permesso:
        print(f"ERRORE: da qui non si può richiedere {azione} a {modulo}.", file=sys.stderr)
        return 2
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    lavoro = {"tipo": "azione", "id": secrets.token_hex(8), "utente": utente, "modulo": modulo, "azione": azione}
    metti_in_coda(imp, lavoro)
    print(lavoro["id"])
    return 0


def pulsanti_dell_assistente() -> set:
    """(modulo, azione) dei pulsanti che il connettore per Claude puo' chiedere: l'elenco del suo modulo, nella cartella
    dello stack (solo l'amministratore del server lo puo' cambiare)."""
    d = leggi_json(PULSANTI_DELL_ASSISTENTE)
    voci = d.get("pulsanti") if isinstance(d, dict) and d.get("formato") == 1 else None
    return {(v["modulo"], v["azione"]) for v in voci or [] if isinstance(v, dict)
            and isinstance(v.get("modulo"), str) and isinstance(v.get("azione"), str)}


def difetto_per_l_assistente(m: dict, a: dict, mid: str, aid: str) -> str:
    """Perche' il connettore non puo' eseguire questo pulsante, oppure "". Oltre all'elenco: niente campi, niente file
    da caricare, niente conferma, mai di notte. Se un aggiornamento aggiungesse una di queste cose a un pulsante
    dell'elenco, il connettore smetterebbe di poterlo eseguire."""
    if (mid, aid) not in pulsanti_dell_assistente():
        return "pulsante non consentito al connettore per Claude"
    if chiede_di(m, a) or riceve_di(m, a) or a.get("conferma"):
        return "il pulsante chiede dati, un file o una conferma: il connettore per Claude non può eseguirlo"
    return ""


def consegna_all_assistente(imp: Impianto, preparato: str, lid: str) -> str:
    """Il file prodotto da un pulsante chiesto dal connettore: lo legge solo lui (gruppo takit-assistente). Restituisce
    "" oppure il motivo per cui non e' stato consegnato."""
    try:
        st = os.lstat(preparato)
    except OSError:
        return "il pulsante è terminato senza produrre il file previsto"
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        return "il pulsante ha prodotto qualcosa che non è un file normale"
    if not 0 < st.st_size <= ASSISTENTE_CONSEGNA_MAX:
        return f"il file prodotto è vuoto o supera {ASSISTENTE_CONSEGNA_MAX >> 20} MB"
    cartella = imp.p(*ASSISTENTE_CONSEGNE)
    try:
        cst = os.lstat(cartella)
        gid = grp.getgrnam(GRUPPO_DELL_ASSISTENTE).gr_gid
    except (OSError, KeyError):
        return "cartella delle consegne del connettore non disponibile: reinstallare il modulo Assistente"
    if not stat.S_ISDIR(cst.st_mode) or cst.st_uid != os.geteuid():
        return "cartella delle consegne del connettore non valida: reinstallare il modulo Assistente"
    pulisci_consegne_dell_assistente(imp)
    arrivo = os.path.join(cartella, lid + ".txt")
    tmp = os.path.join(cartella, f".{lid}.{secrets.token_hex(4)}")
    try:
        with open(preparato, "rb") as dentro, open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600),
                                                   "wb") as fuori:
            shutil.copyfileobj(dentro, fuori)
            os.fchown(fuori.fileno(), -1, gid)
            os.fchmod(fuori.fileno(), 0o640)
        os.replace(tmp, arrivo)
    except OSError:
        togli(tmp)
        return "impossibile consegnare il file al connettore"
    return ""


def pulisci_consegne_dell_assistente(imp: Impianto) -> None:
    """Restano al massimo 10 file, ognuno al massimo un giorno."""
    cartella = imp.p(*ASSISTENTE_CONSEGNE)
    try:
        nomi = sorted(os.listdir(cartella), key=lambda n: os.lstat(os.path.join(cartella, n)).st_mtime, reverse=True)
    except OSError:
        return
    for i, n in enumerate(nomi):
        percorso = os.path.join(cartella, n)
        try:
            if i >= 10 or time.time() - os.lstat(percorso).st_mtime > ASSISTENTE_CONSEGNA_ORE * 3600:
                togli(percorso)
        except OSError:
            pass


def leggi_richiesta_dell_assistente(percorso: str) -> Optional[dict]:
    """Una richiesta lasciata dal connettore: un file normale, piccolo, senza seguire collegamenti. Poi si toglie."""
    try:
        fd = os.open(percorso, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        togli(percorso)
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > 2048:
            return None
        dati = os.read(fd, 2049)
    finally:
        os.close(fd)
        togli(percorso)
    try:
        r = json.loads(dati.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return r if isinstance(r, dict) else None


def cmd_assistente(imp: Impianto, adesso: Optional[float] = None) -> int:
    """Le richieste di pulsanti del connettore per Claude: ognuna si ricontrolla e va in coda come un pulsante premuto
    dalla pagina, con il nome di chi l'ha chiesta preceduto da "claude.". Una richiesta respinta lascia comunque un
    risultato, cosi' il connettore (e la console) sanno perche'."""
    if os.geteuid() != 0 and not os.environ.get("TAKIT_PROVA_CHIEDI"):
        print("ERRORE: solo l'amministratore del server può eseguire le richieste del connettore.", file=sys.stderr)
        return 1
    cartella = imp.p(*ASSISTENTE_RICHIESTE)
    try:
        nomi = sorted(os.listdir(cartella))
    except OSError:
        return 0
    adesso = adesso if adesso is not None else time.time()
    conto = leggi_json(imp.p(*ASSISTENTE_CONTO))
    recenti = [t for t in (conto.get("chieste") if isinstance(conto, dict) else None) or []
               if isinstance(t, (int, float)) and adesso - t < 3600]
    for d in (LAVORI, TMP, ESITI):
        os.makedirs(imp.p(*d), exist_ok=True)
    s = None
    for nome in nomi[:20]:
        percorso = os.path.join(cartella, nome)
        m = RE_RICHIESTA_ASSISTENTE.match(nome)
        if not m:
            if not nome.startswith("."):
                togli(percorso)
            continue
        r = leggi_richiesta_dell_assistente(percorso)
        if not (r and set(r) == {"id", "utente", "modulo", "azione"} and all(isinstance(r[k], str) for k in r)
                and r["id"] == m.group(1) and RE_UTENTE.match(r["utente"])
                and controlla.RE_ID.match(r["modulo"]) and controlla.RE_ID.match(r["azione"])):
            continue
        utente = (PREFISSO_ASSISTENTE + r["utente"])[:64]
        esito = {"id": r["id"], "tipo": "azione", "modulo": r["modulo"], "azione": r["azione"], "assistente": True,
                 "nome": f"{r['modulo']}: {r['azione']}", "utente": utente, "inizio": int(adesso), "fine": int(adesso),
                 "codice": 2}
        if (r["modulo"], r["azione"]) not in pulsanti_dell_assistente():
            salva_esito(imp, dict(esito, uscita="== In breve\nERRORE: pulsante non consentito al connettore per Claude."))
            continue
        if len(recenti) >= ASSISTENTE_ALL_ORA:
            salva_esito(imp, dict(esito, uscita=f"== In breve\nERRORE: il connettore per Claude ha già chiesto "
                                               f"{ASSISTENTE_ALL_ORA} pulsanti nell'ultima ora. Riprovare più tardi."))
            continue
        s = s or carica_stack(imp)
        if s.errori or r["modulo"] not in moduli_in_uso(s, imp) or not e_installato(
                s.moduli[r["modulo"]], r["modulo"], leggi_installati(imp)):
            salva_esito(imp, dict(esito, uscita=f"== In breve\nERRORE: il modulo {r['modulo']} non è installato su "
                                               "questo server."))
            continue
        recenti.append(adesso)
        metti_in_coda(imp, {"tipo": "azione", "id": r["id"], "utente": utente, "modulo": r["modulo"],
                            "azione": r["azione"], "assistente": True})
    scrivi_json(imp.p(*ASSISTENTE_CONTO), {"chieste": recenti}, 0o600)
    pulisci_consegne_dell_assistente(imp)
    return 0


def a_fondo_di(m: dict) -> Optional[dict]:
    """La prova su una copia di una versione nuova, se il modulo la sa fare: {"memoria_mb", "minuti"}, altrimenti None."""
    f = ((m.get("versione") or {}).get("prova") or {}).get("a_fondo")
    return ({"memoria_mb": int(f.get("memoria_mb", 0)), "minuti": int(f.get("minuti", 30)), "di_notte": f.get("di_notte") is True}
            if isinstance(f, dict) else None)


def cmd_notte(imp: Impianto) -> int:
    """Il giro di ogni notte: mette in coda i pulsanti che le schede dei moduli installati segnano con
    "ogni_notte". Li esegue chi lavora, come ogni altra richiesta e dopo quelle gia' in coda; nella console
    resta un risultato solo quando un pulsante ha fatto qualcosa o non c'e' riuscito."""
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: le operazioni notturne non vengono avviate.\n  - " + "\n  - ".join(s.errori[:5]))
        return 2
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    installati, quanti = leggi_installati(imp), 0
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if not e_installato(m, mid, installati):
            continue
        for a in controlla.azioni_di(m):
            if ogni_notte(m, a):
                metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DI_NOTTE,
                                    "modulo": mid, "azione": a["id"], "di_notte": True})
                print(f"  in coda: {m['nome']}, {a['nome']}")
                quanti += 1
    # (23/11/2026) le versioni nuove il cui controllo di compatibilita' non si e' potuto fare (di solito si fa subito,
    # dopo il controllo degli aggiornamenti): si riprova di notte. E (23/11: "Il server deve essere autonomo")
    # la prova su una copia delle versioni che il controllo leggero lascia "da verificare", se la scheda dice che il
    # server la fa da solo: il motore la fa partire solo se il server e' libero, altrimenti la rimanda.
    trovati = leggi_json(imp.p(*aggiornamenti.FILE)) or {}
    for mid in moduli_in_uso(s, imp):
        m = s.moduli[mid]
        if not (e_installato(m, mid, installati) and aggiornamenti.con_versione(m) and m["versione"].get("prova")):
            continue
        ultima = str(((trovati.get("moduli") or {}).get(mid) or {}).get("ultima") or "")
        if not (ultima and aggiornamenti.piu_nuova(ultima, aggiornamenti.installata(imp, mid, m))):
            continue
        esito = aggiornamenti.compatibilita(imp, mid, m, ultima, s.cartella_di[mid])["esito"]
        if esito == "da-provare":
            azione, cosa = "sistema-prova-versione", "controllo di compatibilità"
        elif esito == "da-verificare" and (a_fondo_di(m) or {}).get("di_notte"):
            azione, cosa = "sistema-prova-a-fondo", "prova su una copia"
        else:
            continue
        metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DI_NOTTE,
                            "modulo": mid, "azione": azione, "di_notte": True})
        print(f"  in coda: {m['nome']}, {cosa} della {ultima}")
        quanti += 1
    print(f"Operazioni notturne: {quanti} " + ("pulsante" if quanti == 1 else "pulsanti") + " da premere.")
    return 0


def cmd_guardia(imp: Impianto, adesso: Optional[float] = None, acceso_da: Optional[int] = None,
                carico: Optional[List[float]] = None) -> int:
    """Dopo ogni giro di sorveglianza: se il controllo in piu' di un modulo non va da due giri e la sua scheda
    nomina un rimedio, mette in coda quel pulsante. Se un modulo con i suoi servizi non risponde proprio da tre
    giri, mette in coda il suo "Riavvia" (non quando il server e' sotto sforzo). Se il disco passa l'80 per cento,
    mette in coda "Libera spazio sul disco", una volta al giorno. Lo esegue chi lavora, e nella console resta il risultato,
    premuto da "lo stack, da solo". Non preme nulla a server appena acceso, subito dopo un altro rimedio, oltre
    tre volte in un giorno, o mentre la console sta gia' facendo un lavoro."""
    # (2.4.0) a ogni giro si rileggono dal login i canali che esistono, per farli scegliere nei campi "canali".
    # Prima di tutto il resto: vale anche quando la guardia poi non preme nulla. Non solleva mai.
    canali.aggiorna(imp)
    s = carica_stack(imp)
    if s.errori:
        print("ERRORE: le schede hanno errori: nessun ripristino automatico viene avviato.")
        return 2
    if salute.rimedi_fermi(imp):
        print("  Ripristini automatici disattivati (pagina Sorveglianza): nessun ripristino viene avviato.")
        return 0
    adesso = time.time() if adesso is None else adesso
    acceso_da = macchina.acceso_da() if acceso_da is None else acceso_da
    misurati = (leggi_json(imp.p(*salute.FILE)) or {}).get("moduli") or {}
    del_server = {x.get("id"): x for x in (leggi_json(imp.p(*salute.FILE)) or {}).get("server") or [] if isinstance(x, dict)}
    premuti = leggi_json(imp.p(*RIMEDI))
    premuti = premuti if isinstance(premuti, dict) else {}
    # quando si e' detto per posta che un rimedio non basta: sta nello stesso file, sotto una voce che non e' un modulo
    detto = premuti.get(GIA_DETTO) if isinstance(premuti.get(GIA_DETTO), dict) else {}
    installati, servizio, cambiato = leggi_installati(imp), Servizio(imp), False

    def premi(chiave: str, nome: str, modulo: str, azione: str, pulsante: str, perche: str, al_giorno: int = RIMEDI_AL_GIORNO,
              frena: str = "", zitto: bool = False) -> None:
        """Mette in coda un pulsante, se e' il caso. "chiave" e' la voce sotto cui si ricorda quando e' stato premuto."""
        nonlocal cambiato
        quando = [x for x in premuti.get(chiave, []) if isinstance(x, (int, float)) and adesso - x < 86400]
        if acceso_da is not None and acceso_da < PAUSA_DOPO_L_AVVIO:
            print(f"  {nome}: da verificare, ma il server è acceso da poco. Si attende il prossimo controllo.")
        elif quando and adesso - max(quando) < PAUSA_TRA_RIMEDI:
            print(f"  {nome}: da verificare, ma il ripristino è stato eseguito da poco. Si attende che abbia effetto.")
        elif len(quando) >= al_giorno and zitto:
            print(f"  {nome}: \"{pulsante}\" è già stato eseguito nelle ultime 24 ore. Lo stato residuo è indicato dalla sorveglianza.")
        elif len(quando) >= al_giorno:
            print(f"ERRORE: {nome}: il ripristino \"{pulsante}\" è già stato eseguito {len(quando)} volte in un giorno "
                  "senza risultato. Non viene più ripetuto: serve un'azione manuale.")
            # lo si dice anche per posta, una volta al giorno: e' il momento in cui lo stack smette di provarci
            if imp.posta and adesso - float(detto.get(chiave) or 0) >= 86400:
                dove = imp.dominio or "questo server"
                testo = (f"Il controllo di {nome} non riesce: {perche or 'motivo non indicato'}.\n"
                         f"Lo stack ha eseguito automaticamente \"{pulsante}\" {len(quando)} volte in un giorno senza risultato.\n"
                         "Non lo ripete fino a 24 ore dal primo tentativo: serve un'azione manuale.\n"
                         + (f"\nConsole: {indirizzo_della_console(imp)}\n" if imp.dominio else ""))
                try:
                    posta.manda(imp, f"takit {dove}: {nome} non si ripristina automaticamente, serve un'azione manuale", testo)
                except Exception:              # noqa: BLE001
                    pass
                detto[chiave], cambiato = int(adesso), True
        elif frena:
            print(f"  {nome}: da verificare, ma {frena}. Si attende il prossimo controllo.")
        elif servizio.in_corso() or any(e_lavoro_vero(n) for n in servizio.coda()):
            print(f"  {nome}: da verificare, ma la console ha già un'operazione in corso. Si attende il prossimo controllo.")
        else:
            for d in (LAVORI, TMP):
                os.makedirs(imp.p(*d), exist_ok=True)
            metti_in_coda(imp, {"tipo": "azione", "id": secrets.token_hex(8), "utente": UTENTE_DI_GUARDIA,
                                "modulo": modulo, "azione": azione})
            quando.append(int(adesso))
            print(f"  in coda: {nome}, {pulsante} ({perche or 'il controllo non riesce'})")
        if quando != premuti.get(chiave):
            premuti[chiave], cambiato = quando, True

    # un riavvio non aiuta un server che non ce la fa: lo carica di piu' (e' quello che e' successo il 18/11/2026)
    carico, processori = macchina.carico() if carico is None else carico, os.cpu_count() or 1
    sforzo = (f"il server è sovraccarico (carico {carico[1]:.1f} su {processori} processori) e un riavvio aumenterebbe il carico"
              if carico and carico[1] / processori >= CARICO_CHE_FRENA else "")
    # ...e nemmeno quando il guaio e' del server intero: far ripartire un modulo non libera un disco e non da' memoria
    fermi_insieme = [mid for mid, v in misurati.items() if isinstance(v, dict) and v.get("tipo") == "errore"
                     and int(v.get("falliti") or 0) >= salute.GIRI_PER_CADERE and (installati.get(mid) or {}).get("acceso")]
    perche_no = (sforzo
                 or ("il disco del server è quasi pieno: occorre prima liberare spazio" if (del_server.get("disco") or {}).get("tipo") == "errore" else "")
                 or ("la memoria del server è quasi esaurita: un riavvio la richiederebbe tutta insieme" if (del_server.get("memoria") or {}).get("tipo") == "avviso" else "")
                 or ("il disco del server è quasi bloccato: il problema è del server, non del modulo" if (del_server.get("lentezza") or {}).get("tipo") == "errore" else "")
                 or (f"{len(fermi_insieme)} moduli sono fermi insieme: la causa è comune, riavviarli singolarmente non serve"
                     if len(fermi_insieme) >= MODULI_FERMI_INSIEME else ""))
    for mid in moduli_in_uso(s, imp):
        m, v = s.moduli[mid], misurati.get(mid)
        if not isinstance(v, dict) or v.get("tipo") != "errore" or not (installati.get(mid) or {}).get("acceso"):
            continue
        if not v.get("provato") and int(v.get("falliti") or 0) >= salute.GIRI_PER_CADERE:
            # un controllo che su questo server non e' mai riuscito puo' essere lui a sbagliare: non gli si affida un riavvio
            print(f"  {m['nome']}: da verificare, ma il suo controllo su questo server non è mai riuscito: nessun ripristino automatico, serve un'azione manuale.")
            continue
        rimedio = m["controllo"].get("rimedio") if controlla.almeno(m, 6) else None
        if v.get("in_piu"):
            # la porta risponde ma un pezzo del modulo no: il rimedio e' quello che dice la sua scheda
            if rimedio and int(v.get("falliti") or 0) >= salute.GIRI_PER_CADERE:
                nome_pulsante = next((a["nome"] for a in controlla.azioni_di(m) if a["id"] == rimedio), rimedio)
                premi(mid, m["nome"], mid, rimedio, nome_pulsante, v.get("testo") or "", frena=perche_no)
        elif ha_servizi(m) and int(v.get("falliti") or 0) >= GIRI_PER_RIAVVIARE:
            # non risponde proprio, da un quarto d'ora: si fa quello che farebbe per prima cosa una persona
            premi("riavvia:" + mid, m["nome"], mid, "sistema-riavvia", AZIONI_DI_SISTEMA["sistema-riavvia"], v.get("testo") or "", frena=perche_no)
    # il disco: sopra l'80 per cento si toglie quello che si puo' rifare, una volta al giorno
    disco = next((x for x in (leggi_json(imp.p(*salute.FILE)) or {}).get("server") or []
                  if isinstance(x, dict) and x.get("id") == "disco"), None)
    if disco and disco.get("rimedio") == "libera-spazio" and disco.get("tipo") in ("avviso", "errore") and "sistema" in s.moduli \
            and any(a["id"] == "libera-spazio" for a in controlla.azioni_di(s.moduli["sistema"])):
        premi("libera-spazio", "Spazio sul disco", "sistema", "libera-spazio", "Libera spazio sul disco", disco.get("testo") or "",
              al_giorno=1, zitto=True)
    if cambiato:
        if detto:
            premuti[GIA_DETTO] = detto
        scrivi_json(imp.p(*RIMEDI), premuti, 0o644)
    return 0


def e_lavoro_vero(nome: str) -> bool:
    return not any(nome.endswith(f"-{t}.json") for t in SENZA_ATTESA)


def guida_dal_vivo(imp: Impianto, coda: List[str], corso: Optional[dict], mandati: Dict[str, str]) -> Optional[dict]:
    """La guida della prima installazione, letta adesso (lo stato scritto da chi lavora resta fermo per tutta la
    durata di un'installazione): che cosa e' gia' stato dato, che cosa e' in attesa, che cosa e' installato. Per
    ogni passo: "fatta", "in_coda" (ricevuta, chi lavora ci arriva appena finisce) oppure "". None se non e' attiva."""
    stato = leggi_json(imp.p(*PRIMA_INSTALLAZIONE))
    if not isinstance(stato, dict) or not stato.get("attiva"):
        return None

    def aspetta(chiave: str) -> bool:
        ident = mandati.get(chiave)
        return bool(ident) and (any(n.endswith(f"-{ident}.json") for n in coda) or (corso or {}).get("id") == ident)

    caricati, risposte = leggi_json(imp.p(*PACCHETTI)), leggi_json(imp.p(*RISPOSTE))
    caricati, risposte = (x if isinstance(x, dict) else {} for x in (caricati, risposte))
    # la password di akadmin si sceglie nel terminale (installa.sh): qui si dice solo se e' stata scelta
    passi = {"password": "fatta" if isinstance(leggi_json(imp.p(*PASSWORD_SCELTA)), dict) else ""}
    passi.update({chiave: "in_coda" if aspetta(chiave) else "" for chiave in mandati})
    passi.update({f"pacchetto:{mid}": "fatta" for mid, v in caricati.items() if isinstance(v, dict)})
    passi.update({f"risposte:{mid}": "fatta" for mid, v in risposte.items() if isinstance(v, dict) and v
                  and not aspetta(f"risposte:{mid}")})
    return {"passi": passi, "mandati": dict(mandati), "installati": sorted(leggi_installati(imp)),
            "aspetta": str(stato.get("aspetta") or ""), "fermo": str(stato.get("fermo") or ""),
            "manca_password": bool(stato.get("manca_password")), "ripristino": bool(stato.get("ripristino"))}


def guida_attiva(imp: Impianto) -> bool:
    stato = leggi_json(imp.p(*PRIMA_INSTALLAZIONE))
    return isinstance(stato, dict) and bool(stato.get("attiva"))


def passi_riusciti(stato: dict, da: int) -> List[str]:
    """I passi finali che risultano fatti dallo stato del server. "moduli" e "telefono" non si possono verificare da
    qui: li segna chi amministra. Il codice e il collaudo valgono solo se controllati dopo "da", la fine della prima
    installazione: prima che il login ci sia, il controllo del codice risponde "niente da controllare"."""
    controlli = {x.get("id"): x for x in stato.get("controlli") or [] if isinstance(x, dict)}
    collaudo = next((e for e in stato.get("esiti") or [] if isinstance(e, dict) and e.get("modulo") == "sistema"
                     and e.get("azione") == "collaudo"), None)
    attivi = bool(stato.get("backup_attivi"))
    fatti = {"codice": (controlli.get("codice") or {}).get("tipo") == "ok" and int(stato.get("controllati") or 0) > da,
             "posta": bool(stato.get("posta_impostata")), "backup": attivi,
             "chiave": attivi and not stato.get("chiave_backup"), "archivio": attivi and not stato.get("backup_solo_qui"),
             "allarme": bool((stato.get("campanello") or {}).get("impostato")),
             "collaudo": bool(collaudo) and collaudo.get("codice") == 0 and int(collaudo.get("fine") or 0) > da,
             "accesso": (stato.get("accesso_diretto") or {}).get("aperto") is False}
    return [p for p, _ in PASSI_DA_COMPLETARE if fatti.get(p)]


def guida_finale(imp: Impianto, stato: dict) -> Optional[dict]:
    """I passi che restano dopo la prima installazione: {"passi": {id: "fatta" | "saltata" | ""}}, oppure None se la
    guida non e' attiva o e' finita. Un server installato prima della 2.10.0 non ha il file: non cambia niente."""
    attiva, segnati = leggi_json(imp.p(*COMPLETAMENTO)), leggi_json(imp.p(*PASSI_FINALI))
    if not isinstance(attiva, dict) or not attiva.get("attiva") or not stato.get("generato"):
        return None
    segnati = segnati if isinstance(segnati, dict) else {}
    riusciti = passi_riusciti(stato, int(attiva.get("da") or 0))
    passi = {p: "fatta" if p in riusciti or segnati.get(p) == "fatta" else
             "saltata" if si_salta and segnati.get(p) == "saltata" else "" for p, si_salta in PASSI_DA_COMPLETARE}
    if passi["backup"] == "saltata":            # senza backup non c'e' una chiave da scaricare ne' niente da mandare fuori
        passi.update({p: passi[p] or "saltata" for p in ("chiave", "archivio")})
    return {"passi": passi} if not all(passi.values()) else None


class Servizio:
    def __init__(self, imp: Impianto):
        self.imp = imp
        self.blocco = threading.Lock()
        # i passi della guida della prima installazione mandati da questa pagina: {"pacchetto:<modulo>" |
        # "risposte:<modulo>": id del lavoro}. Servono a dire "ricevuto, in attesa" finche' chi lavora non ci arriva
        self.passi: Dict[str, str] = {}
        self.blocco_carico = threading.Lock()      # un file alla volta
        self.misuratore = macchina.Misuratore()

    def misure_del_server(self, moduli: List[dict]) -> Optional[dict]:
        """Quanto lavora il server adesso. Lo legge chi serve la pagina, a ogni richiesta: e' roba di un attimo."""
        try:
            nomi = leggi_json(self.imp.p(*macchina.CONTENITORI))
            return self.misuratore.misura(self.imp.dati, nomi if isinstance(nomi, dict) else {},
                                          {m["id"]: m["nome"] for m in moduli if isinstance(m, dict) and "id" in m})
        except Exception:                      # noqa: BLE001 - una misura che non riesce non deve togliere la pagina
            return None

    def coda(self) -> List[str]:
        try:
            return sorted(os.listdir(self.imp.p(*LAVORI)))
        except OSError:
            return []

    def in_corso(self) -> Optional[dict]:
        d = leggi_json(self.imp.p(*IN_CORSO))
        if isinstance(d, dict) and time.time() - int(d.get("inizio") or 0) < ATTESA_SISTEMA + 300:
            return d
        return None

    def accoda(self, lavoro: dict) -> None:
        metti_in_coda(self.imp, lavoro)

    def guida(self, coda: List[str], corso: Optional[dict]) -> Optional[dict]:
        return guida_dal_vivo(self.imp, coda, corso, self.passi)

    def ricevi_pacchetto(self, mid: str, nome: str, lunga: int, flusso, utente: str) -> Tuple[int, dict]:
        """Riceve il pacchetto che un modulo aspetta (formato 3) e lo lascia, con la sua impronta, a chi lavora."""
        stato = leggi_json(self.imp.p(*STATO), {}) or {}
        m = next((x for x in stato.get("moduli", []) if x.get("id") == mid), None) if controlla.RE_ID.match(mid or "") else None
        regole = (m or {}).get("pacchetto")
        if not regole or stato.get("fermo"):
            return 404, {"errore": "questo modulo non prevede il caricamento di file"}
        codice, risposta = self._ricevi(regole, nome, lunga, flusso, {"tipo": "pacchetto", "utente": utente, "modulo": mid})
        if codice == 200:
            self.passi[f"pacchetto:{mid}"] = risposta["id"]
        return codice, risposta

    def ricevi_file(self, mid: str, aid: str, nome: str, lunga: int, flusso, utente: str) -> Tuple[int, dict]:
        """Riceve il file di un pulsante che ne riceve uno (formato 11, per esempio un backup) e mette in coda il
        pulsante con quel file. Il file lo apre e lo controlla il pulsante: qui solo nome, grandezza e impronta."""
        stato = leggi_json(self.imp.p(*STATO), {}) or {}
        m = next((x for x in stato.get("moduli", []) if x.get("id") == mid), None) if controlla.RE_ID.match(mid or "") else None
        a = next((x for x in (m or {}).get("azioni", []) if x.get("id") == aid), None) if controlla.RE_ID.match(aid or "") else None
        regole = (a or {}).get("riceve")
        if not regole or stato.get("fermo"):
            return 404, {"errore": "questo pulsante non esiste più o non prevede file: ricaricare la pagina"}
        return self._ricevi(regole, nome, lunga, flusso,
                            {"tipo": "azione", "utente": utente, "modulo": mid, "azione": aid})

    def _ricevi(self, regole: dict, nome: str, lunga: int, flusso, lavoro: dict) -> Tuple[int, dict]:
        """Riceve un file dalla pagina e lo lascia, con la sua impronta, a chi lavora. Qui non si apre nulla.
        Se nel frattempo e' partito un altro lavoro (il giro di notte, un rimedio della guardia), il file non si
        butta: il suo lavoro va in coda e parte dopo. Caricare di nuovo qualche GB sarebbe peggio che aspettare."""
        if not (RE_NOME_FILE.match(nome or "") and nome.startswith(regole["prefisso"]) and nome.endswith(regole["estensione"])):
            return 400, {"errore": f"il nome del file deve iniziare con {regole['prefisso']} e finire con {regole['estensione']}, "
                                   "così come è stato scaricato (senza spazi o parentesi aggiunti dal computer)"}
        if lunga <= 0 or lunga > regole["massimo_mb"] * (1 << 20):
            return 413, {"errore": f"il file è vuoto o supera {regole['massimo_mb']} MB"}
        cartella = self.imp.p(*CARICATI)
        os.makedirs(cartella, mode=0o700, exist_ok=True)
        if shutil.disk_usage(cartella).free < lunga * 2 + (1 << 28):
            return 507, {"errore": "spazio insufficiente sul server per questo file"}
        if not self.blocco_carico.acquire(blocking=False):
            return 409, {"errore": "un altro caricamento è in corso: attendere il termine"}
        parte = os.path.join(cartella, secrets.token_hex(8))
        try:
            for vecchio in os.listdir(cartella):        # avanzi di caricamenti interrotti
                if time.time() - os.stat(os.path.join(cartella, vecchio)).st_mtime > 3600 * 3:
                    togli(os.path.join(cartella, vecchio))
            impronta_file, restano = hashlib.sha256(), lunga
            with open(os.open(parte + ".parte", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                while restano:
                    pezzo = flusso.read(min(PEZZO, restano))
                    if not pezzo:
                        raise OSError("il caricamento si è interrotto")
                    f.write(pezzo)
                    impronta_file.update(pezzo)
                    restano -= len(pezzo)
            os.replace(parte + ".parte", parte + ".dato")
            lavoro = dict(lavoro, id=secrets.token_hex(8), file=os.path.basename(parte) + ".dato", nome=nome,
                          sha256=impronta_file.hexdigest(), byte=lunga, ora=int(time.time()))
            with self.blocco:
                self.accoda(lavoro)
            return 200, {"id": lavoro["id"]}
        except OSError:
            togli(parte + ".parte")
            togli(parte + ".dato")
            return 400, {"errore": "caricamento interrotto: riprovare"}
        finally:
            self.blocco_carico.release()

    def chiudi_accesso(self, utente: str, diretto: bool) -> Tuple[int, dict]:
        """Chiudere il secondo accesso si puo' solo entrando dal login: cosi' non si resta chiusi fuori."""
        if diretto:
            return 403, {"errore": "l'accesso diretto si disattiva solo entrando dal login: così si ha la certezza che il login funzioni"}
        with self.blocco:
            if self.in_corso() or any(e_lavoro_vero(n) for n in self.coda()):
                return 409, {"errore": "un'altra operazione è in corso: attendere il termine"}
            lavoro = {"tipo": "accesso", "fai": "chiudi", "id": secrets.token_hex(8), "utente": utente, "ora": int(time.time())}
            self.accoda(lavoro)
        return 200, {"id": lavoro["id"]}

    def visto(self, dati, utente: str) -> Tuple[int, dict]:
        """(13/12/2026) Chi amministra ha visto un fatto della sorveglianza (un riavvio non chiesto): esce dalle cose da
        fare, per tutti. Vale per quel fatto: uno nuovo torna tra le cose da fare."""
        if (not isinstance(dati, dict) or set(dati) != {"id", "evento"} or not isinstance(dati["id"], str)
                or not isinstance(dati["evento"], int) or isinstance(dati["evento"], bool)):
            return 400, {"errore": "richiesta non valida"}
        stato = leggi_json(self.imp.p(*STATO))
        controlli = stato.get("controlli") if isinstance(stato, dict) else None
        if not any(isinstance(x, dict) and x.get("id") == dati["id"] and x.get("evento") == dati["evento"]
                   for x in controlli or []):
            return 404, {"errore": "evento non più presente: ricaricare la pagina"}
        with self.blocco:
            visti = leggi_json(self.imp.p(*VISTI))
            visti = {k: v for k, v in visti.items() if isinstance(v, dict)} if isinstance(visti, dict) else {}
            visti[dati["id"]] = {"evento": dati["evento"], "da": utente, "quando": int(time.time())}
            scrivi_json(self.imp.p(*VISTI), visti, 0o600)
        return 200, {"ok": True}

    def passo(self, dati, utente: str) -> Tuple[int, dict]:
        """(2.10.0) Un passo finale della guida che si puo' saltare: segnato come saltato o come fatto, o ripreso."""
        if (not isinstance(dati, dict) or set(dati) != {"passo", "come"}
                or not all(isinstance(v, str) for v in dati.values())
                or dati["come"] not in ("saltata", "fatta", "") or dati["passo"] not in dict(PASSI_DA_COMPLETARE)):
            return 400, {"errore": "richiesta non valida"}
        if not dict(PASSI_DA_COMPLETARE)[dati["passo"]]:
            return 409, {"errore": "questo passo non si può saltare"}
        self.segna_i_passi({dati["passo"]: dati["come"]})
        return 200, {"ok": True}

    def segna_i_passi(self, nuovi: Dict[str, str]) -> None:
        with self.blocco:
            segnati = leggi_json(self.imp.p(*PASSI_FINALI))
            segnati = segnati if isinstance(segnati, dict) else {}
            if any(segnati.get(k) != v for k, v in nuovi.items()):
                scrivi_json(self.imp.p(*PASSI_FINALI), dict(segnati, **nuovi), 0o600)

    def finale(self, stato: dict) -> Optional[dict]:
        """La guida finale. Un passo riuscito si annota: il collaudo esce presto dalle ultime operazioni, e un avviso di
        domani non deve far tornare indietro la guida (ci pensano le cose da fare)."""
        attiva = leggi_json(self.imp.p(*COMPLETAMENTO))
        if not isinstance(attiva, dict) or not attiva.get("attiva") or not stato.get("generato"):
            return None
        self.segna_i_passi({p: "fatta" for p in passi_riusciti(stato, int(attiva.get("da") or 0))})
        return guida_finale(self.imp, stato)

    def stato(self, utente: str, diretto: bool = False) -> dict:
        stato = leggi_json(self.imp.p(*STATO))
        coda, corso = self.coda(), self.in_corso()
        vecchio = not isinstance(stato, dict) or time.time() - int(stato.get("generato") or 0) > 120
        if vecchio and not coda and not corso:
            with self.blocco:
                if not self.coda():
                    self.accoda({"tipo": "stato"})
                    coda = self.coda()
        if not isinstance(stato, dict):
            stato = {"console": VERSIONE, "generato": 0, "profilo": {"id": self.imp.profilo, "nome": self.imp.profilo,
                                                                      "stato": ""},
                     "dominio": self.imp.dominio, "estensioni": 0, "fermo": True, "errori": [], "avvisi": [],
                     "moduli": [], "esiti": [], "in_attesa": True}
        stato["utente"] = utente
        stato["diretto"] = diretto
        stato["server"] = self.misure_del_server(stato.get("moduli") or [])
        # (13/12/2026) i fatti della sorveglianza gia' visti da chi amministra: la pagina non li mette tra le cose da fare
        visti = leggi_json(self.imp.p(*VISTI))
        visti = visti if isinstance(visti, dict) else {}
        stato["controlli"] = [dict(x, visto={"da": str(visti[x["id"]].get("da") or ""), "quando": int(visti[x["id"]].get("quando") or 0)})
                              if isinstance(x, dict) and x.get("evento") and isinstance(visti.get(x.get("id")), dict)
                              and visti[x["id"]].get("evento") == x["evento"] else x
                              for x in stato.get("controlli") or []]
        if corso:
            corso["uscita"] = leggi(self.imp.p(*IN_CORSO_TESTO))[-3000:]
        stato["in_corso"] = corso
        stato["guida"] = self.guida(coda, corso)
        stato["finale"] = self.finale(stato) if not stato["guida"] else None
        # (12/12/2026) il giro "Aggiorna tutto" con le sue tappe, letto adesso: lo stato scritto da chi lavora
        # resta fermo per tutta la durata di un passo
        sistema = next((m for m in stato.get("moduli") or [] if isinstance(m, dict) and m.get("id") == "sistema"), None)
        stato["giro"] = giro_dal_vivo(self.imp, coda, corso,
                                      {a.get("id") for a in sistema.get("azioni") or [] if isinstance(a, dict)} if sistema else None)
        stato["in_coda"] = not corso and any(e_lavoro_vero(n) for n in coda)
        stato["aggiorno"] = bool(coda)
        return stato

    def azione(self, dati, utente: str) -> Tuple[int, dict]:
        if not isinstance(dati, dict):
            return 400, {"errore": "richiesta non valida"}
        mid, aid = dati.get("modulo"), dati.get("azione")
        if not (isinstance(mid, str) and isinstance(aid, str)
                and controlla.RE_ID.match(mid) and controlla.RE_ID.match(aid)):
            return 400, {"errore": "richiesta non valida"}
        stato = leggi_json(self.imp.p(*STATO), {}) or {}
        if stato.get("fermo"):
            return 409, {"errore": "le schede hanno errori: i pulsanti restano disattivati fino alla correzione"}
        m = next((x for x in stato.get("moduli", []) if x.get("id") == mid), None)
        di_sistema = bool(m) and aid in AZIONI_DI_SISTEMA and bool(m.get("sistema"))
        a = next((x for x in (m or {}).get("azioni", []) if x.get("id") == aid), None)
        if not m or not (di_sistema or a):
            return 404, {"errore": "questo pulsante non esiste più: ricaricare la pagina"}
        if not di_sistema and a.get("riceve"):
            return 400, {"errore": "questo pulsante richiede un file: sceglierlo dalla pagina"}
        if aid == "sistema-disinstalla" and not (m.get("classe") == "aggiuntivo" and m["sistema"].get("installato")):
            return 409, {"errore": "si disinstallano solo i moduli aggiuntivi installati: gli altri si possono spegnere"}
        if aid == "sistema-prova-versione" and not (m["sistema"].get("installato") and (m.get("versione") or {}).get("nuova")
                                                     and (m.get("versione") or {}).get("si_prova")):
            return 409, {"errore": "per questo modulo non c'è una nuova versione da controllare"}
        if aid == "sistema-prova-a-fondo" and not (m["sistema"].get("installato") and (m.get("versione") or {}).get("nuova")
                                                    and (m.get("versione") or {}).get("a_fondo")):
            return 409, {"errore": "per questo modulo non c'è una nuova versione da provare su una copia"}
        if aid == "sistema-cancella-dati" and not (m.get("classe") == "aggiuntivo" and not m["sistema"].get("installato")
                                                   and m["sistema"].get("dati_rimasti")):
            return 409, {"errore": "si eliminano solo i dati residui di un modulo aggiuntivo disinstallato"}
        if aid == "sistema-installa" and not m["sistema"].get("installato") and in_attesa_del_ripristino(self.imp):
            return 409, {"errore": "questo server attende il ripristino di un backup: i moduli li installa \"Ripristina un "
                                   "backup\", nella pagina Backup. Installarli prima lo renderebbe impossibile"}
        # i campi scritti dall'amministratore: qui un primo controllo, per dirgli subito che cosa non va
        campi = dati.get("campi")
        if di_sistema:
            domande = list(m["sistema"].get("domande") or []) if aid in CON_RISPOSTE else []
            if aid == "sistema-risposte" and not domande:
                return 404, {"errore": "questo modulo non richiede dati all'installazione"}
            servono = aid == "sistema-risposte" or (aid == "sistema-installa" and m["sistema"].get("senza_risposta"))
            difetto = difetto_dei_campi(domande, campi) if (servono or campi) and domande else \
                difetto_dei_campi([], campi)
        else:
            difetto = difetto_dei_campi(list((a or {}).get("chiede") or []), campi)
        if difetto:
            return 400, {"errore": difetto}
        # durante la prima installazione i dati che un modulo chiede si possono dare anche mentre se ne installa un
        # altro: e' solo un salvataggio, e chi lavora ci arriva appena ha finito (la guida dice "ricevuto")
        della_guida = aid == "sistema-risposte" and guida_attiva(self.imp)
        with self.blocco:
            if not della_guida and (self.in_corso() or any(e_lavoro_vero(n) for n in self.coda())):
                return 409, {"errore": "un'altra operazione è in corso: attendere il termine"}
            lavoro = {"tipo": "azione", "id": secrets.token_hex(8), "utente": utente, "modulo": mid, "azione": aid,
                      "ora": int(time.time())}
            if campi:
                lavoro["campi"] = campi
            self.accoda(lavoro)
            if della_guida:
                self.passi[f"risposte:{mid}"] = lavoro["id"]
        return 200, {"id": lavoro["id"]}

    def consegna_pronta(self, gettone: str) -> bool:
        d = leggi_json(self.imp.p(*CONSEGNE, gettone + ".json")) if RE_GETTONE.match(gettone or "") else None
        return (isinstance(d, dict) and int(d.get("scade") or 0) > time.time()
                and not os.path.exists(self.imp.p(*RITIRATE, gettone)))

    def apri_consegna(self, gettone: str) -> Tuple[int, dict, Optional[BinaryIO]]:
        """Apre il file da dare, una volta sola: chi arriva per secondo, o tardi, non lo trova piu'. Restituisce
        (codice, quello che se ne sa o l'errore, il file aperto). Il file si da' a pezzi, leggendolo dal disco: puo'
        essere un backup di qualche GB. Chi lo da' chiama poi consegnato(), che dice se e' arrivato tutto."""
        sparito = (410, {"errore": "file non più disponibile: già scaricato oppure scaduto. "
                                    "Premere di nuovo il pulsante per prepararne un altro."}, None)
        if not RE_GETTONE.match(gettone or ""):
            return 400, {"errore": "richiesta non valida"}, None
        d = leggi_json(self.imp.p(*CONSEGNE, gettone + ".json"))
        if not isinstance(d, dict) or int(d.get("scade") or 0) <= time.time() or not isinstance(d.get("nome"), str):
            return sparito
        segni = self.imp.p(*RITIRATE)
        os.makedirs(segni, mode=0o700, exist_ok=True)
        try:        # il segno si mette prima di dare il file: due richieste insieme non lo ricevono tutte e due
            os.close(os.open(os.path.join(segni, gettone), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except OSError:
            return sparito
        try:
            for vecchio in os.listdir(segni):
                if time.time() - os.stat(os.path.join(segni, vecchio)).st_mtime > 86400:
                    togli(os.path.join(segni, vecchio))
            fd = os.open(self.imp.p(*CONSEGNE, gettone + ".dato"), os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            return sparito
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= CONSEGNA_MAX or st.st_size != d.get("byte"):
            os.close(fd)
            return sparito
        return 200, {"nome": d["nome"], "byte": st.st_size}, os.fdopen(fd, "rb")

    def consegnato(self, gettone: str, arrivato: bool) -> None:
        """Il file e' stato dato tutto: chi lavora lo toglie dal server. Se il collegamento si e' interrotto a meta'
        (un backup grande, una rete che cade) il segno si toglie: entro il suo tempo si puo' scaricare di nuovo."""
        if not RE_GETTONE.match(gettone or ""):
            return
        if arrivato:
            with self.blocco:
                self.accoda({"tipo": "consegna", "gettone": gettone})
        else:
            togli(self.imp.p(*RITIRATE, gettone))

    def esito(self, lid: str) -> Tuple[int, dict]:
        if not RE_LAVORO.match(lid):
            return 400, {"errore": "richiesta non valida"}
        try:
            nomi = os.listdir(self.imp.p(*ESITI))
        except OSError:
            nomi = []
        for n in nomi:
            if n.endswith(f"-{lid}.json"):
                e = leggi_json(self.imp.p(*ESITI, n))
                if isinstance(e, dict):
                    if isinstance(e.get("consegna"), dict):     # c'e' ancora, quel file?
                        e["consegna"]["pronta"] = self.consegna_pronta(str(e["consegna"].get("gettone") or ""))
                    return 200, e
        return 404, {"errore": "non trovato"}


def leggi_pagina() -> str:
    with open(os.path.join(QUI, "pagina.html"), encoding="utf-8") as f:
        return f.read().replace("@@VERSIONE@@", VERSIONE)


def leggi_icona() -> bytes:
    with open(os.path.join(QUI, "icona.svg"), "rb") as f:
        return f.read()


# (11/12/2026) I caratteri della console stanno nello stack (marca/caratteri/LEGGIMI.md): la pagina non carica
# niente da fuori, e la console deve funzionare anche su un server senza internet. Si consegnano solo questi file,
# con questi nomi; se uno manca la pagina usa il carattere del dispositivo.
CARATTERI = ("AtkinsonHyperlegibleNext-wght.woff2", "AtkinsonHyperlegibleMono-wght.woff2")
GIORNI_DEI_CARATTERI = 30


def leggi_caratteri() -> Dict[str, bytes]:
    letti = {}
    for nome in CARATTERI:
        try:
            with open(os.path.join(os.path.dirname(QUI), "marca", "caratteri", nome), "rb") as f:
                letti[nome] = f.read()
        except OSError:
            pass
    return letti


# --------------------------------------------------------------------------
# Il secondo accesso: una password al posto del login
# --------------------------------------------------------------------------
def impronta(password: str, sale: bytes) -> str:
    return hashlib.scrypt(password.encode("utf-8"), salt=sale, n=2 ** 14, r=8, p=1, dklen=32).hex()


def accesso_aperto(imp: Impianto) -> Optional[dict]:
    d = leggi_json(imp.p(*ACCESSO))
    if isinstance(d, dict) and isinstance(d.get("impronta"), str) and isinstance(d.get("sale"), str):
        return d
    return None


class AccessoDiretto:
    """Chi entra con la password. Le sessioni valgono finche' l'accesso resta aperto con quella password."""

    def __init__(self, imp: Impianto):
        self.imp = imp
        self.sessioni: Dict[str, Tuple[float, str]] = {}
        self.falliti: Dict[str, List[float]] = {}         # indirizzo -> quando ha sbagliato
        self.blocco = threading.Lock()
        self.controlli = threading.BoundedSemaphore(CONTROLLI_INSIEME)

    def entra(self, password: str, da: str = "") -> Tuple[int, str]:
        """Restituisce (200, gettone) oppure (403 password sbagliata o accesso chiuso | 429 troppi tentativi, "").

        (2.8.2) Il conto e' per indirizzo ("da"): prima era uno solo, e cinque errori di un estraneo fermavano anche
        l'amministratore. Il tentativo si conta prima del controllo e si toglie se la password e' giusta: contandolo
        dopo, tante richieste insieme passavano tutte oltre il limite."""
        d = accesso_aperto(self.imp)
        if d is None:
            return 403, ""
        adesso = time.time()
        with self.blocco:
            recenti = {k: [x for x in v if adesso - x < PAUSA_SECONDI] for k, v in self.falliti.items()}
            self.falliti = {k: v for k, v in recenti.items() if v}
            suoi = self.falliti.setdefault(da, [])
            if len(suoi) >= TENTATIVI:
                return 429, ""
            suoi.append(adesso)
        with self.controlli:
            try:
                giusta = hmac.compare_digest(impronta(password[:200], bytes.fromhex(d["sale"])), d["impronta"])
            except ValueError:
                giusta = False
        with self.blocco:
            if not giusta:
                return 403, ""
            if adesso in self.falliti.get(da, []):
                self.falliti[da].remove(adesso)
            gettone = secrets.token_urlsafe(32)
            self.sessioni = {k: v for k, v in self.sessioni.items() if v[0] > adesso}
            self.sessioni[gettone] = (adesso + SESSIONE_ORE * 3600, d["impronta"])
        return 200, gettone

    def vale(self, gettone: str) -> bool:
        voce = self.sessioni.get(gettone)
        d = accesso_aperto(self.imp)
        return bool(voce and d and voce[0] > time.time() and hmac.compare_digest(voce[1], d["impronta"]))


POLITICA_DELLA_PAGINA = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
                         "frame-ancestors 'none'")
PAGINA_ACCESSO = """<!doctype html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Console takit</title><link rel="icon" href="/icona.svg">
<style>@font-face{font-family:"Atkinson Hyperlegible Next";font-style:normal;font-weight:200 800;font-display:swap;src:url("/caratteri/AtkinsonHyperlegibleNext-wght.woff2") format("woff2")}
body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;background:#14181d;color:#f2f4f6;
font:16px/1.5 "Atkinson Hyperlegible Next",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{width:min(92vw,400px);background:#1e242b;border:1px solid #2e3640;border-radius:14px;padding:26px}
img{width:44px;height:44px;border-radius:11px}h1{font-size:1.3rem;margin:14px 0 4px;letter-spacing:-.01em}
p{margin:0 0 18px;color:#c2cad3}label{display:block;font-weight:600;margin-bottom:6px}
input{width:100%;box-sizing:border-box;font:inherit;padding:11px 12px;border-radius:10px;border:1px solid #2e3640;background:#10141a;color:inherit}
button{width:100%;margin-top:14px;font:inherit;font-weight:650;padding:12px;border:0;border-radius:10px;background:#ff7a1a;color:#14181d;cursor:pointer}
.no{color:#ff6b5e;font-weight:600;margin:14px 0 0}.nota{color:#f2f4f6;margin:0 0 18px;padding:10px 12px;border-left:3px solid #ff7a1a;background:#10141a;border-radius:6px}input:focus-visible,button:focus-visible{outline:3px solid #ff7a1a;outline-offset:2px}</style></head>
<body><main><img src="/icona.svg" alt=""><h1>Console takit</h1>@@CORPO@@</main></body></html>
"""
MODULO_ACCESSO = """<p>Accesso diretto, con la password impostata all'installazione.</p>@@SOPRA@@
<form method="post" action="/accedi"><label for="p">Password</label>
<input id="p" name="password" type="password" autocomplete="current-password" autofocus required>
<button type="submit">Entra</button></form>@@NOTA@@"""
NOTE_ACCESSO = {"1": "Password errata.", "2": "Troppi tentativi: riprovare tra cinque minuti.",
                # ci manda la pagina quando il suo login non vale piu': qui il login vive nella console, e si perde
                # ogni volta che la console riparte (per esempio dopo "Aggiorna lo stack")
                "3": "La console è stata riavviata, come avviene dopo un aggiornamento dello stack: "
                     "accedere di nuovo con la password. Il lavoro in corso è ancora nella pagina."}
NOTE_DI_ERRORE = ("1", "2")


def gestore_per(servizio: Servizio, diretto: Optional[AccessoDiretto] = None):
    """Il gestore delle richieste. Con "diretto" e' quello del secondo accesso: li' conta solo la password,
    e quello che il browser dice di essere (le intestazioni del login) non viene nemmeno letto."""
    pagina, icona, caratteri = leggi_pagina().encode("utf-8"), leggi_icona(), leggi_caratteri()

    class Gestore(http.server.BaseHTTPRequestHandler):
        server_version = "takit-console"
        sys_version = ""
        timeout = 15

        def log_message(self, *a):
            pass

        def _manda(self, codice: int, dati, tipo: str = "application/json; charset=utf-8", in_piu=(), tieni: int = 0) -> None:
            corpo = dati if isinstance(dati, bytes) else json.dumps(dati, ensure_ascii=False).encode("utf-8")
            self.send_response(codice)
            self.send_header("Content-Type", tipo)
            # tutto quello che la console risponde vale per adesso e non si tiene da parte; solo i caratteri, che
            # non dicono niente del server e non cambiano, il browser li tiene ("tieni", in secondi)
            self.send_header("Cache-Control", f"public, max-age={tieni}" if tieni else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            # La pagina e' un file solo, con il suo programma e il suo stile dentro: puo' parlare solo con la console,
            # non carica niente da fuori e non si lascia mettere dentro la pagina di un altro sito (che potrebbe far
            # premere un pulsante all'amministratore senza che se ne accorga)
            self.send_header("Content-Security-Policy", POLITICA_DELLA_PAGINA)
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
            self.send_header("Strict-Transport-Security", "max-age=31536000")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Content-Length", str(len(corpo)))
            for nome, valore in in_piu:
                self.send_header(nome, valore)
            self.end_headers()
            self.wfile.write(corpo)

        def _manda_file(self, file: BinaryIO, lunga: int, nome: str) -> None:
            """Da' un file a pezzi, con le stesse regole di sicurezza di tutto il resto: non si tiene in memoria."""
            self.send_response(200)
            for chiave, valore in (("Content-Type", "application/octet-stream"), ("Cache-Control", "no-store"),
                                   ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                                   ("Content-Security-Policy", POLITICA_DELLA_PAGINA), ("Referrer-Policy", "no-referrer"),
                                   ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"),
                                   ("Strict-Transport-Security", "max-age=31536000"),
                                   ("Cross-Origin-Opener-Policy", "same-origin"), ("Content-Length", str(lunga)),
                                   ("Content-Disposition", f'attachment; filename="{nome}"')):
                self.send_header(chiave, valore)
            self.end_headers()
            # a pezzi piccoli: ogni scrittura deve finire entro il tempo del collegamento (15 secondi), e con una rete
            # lenta un pezzo da 1 MB non ci starebbe; uno da 64 KB si', anche a 5 KB al secondo
            restano = lunga
            while restano:
                pezzo = file.read(min(PEZZO_DATO, restano))
                if not pezzo:
                    raise OSError("il file si è accorciato durante l'invio")
                self.wfile.write(pezzo)
                restano -= len(pezzo)
            self.wfile.flush()

        def _utente(self) -> str:
            if diretto is not None:
                for pezzo in (self.headers.get("Cookie") or "").split(";"):
                    nome, _, valore = pezzo.strip().partition("=")
                    if nome == BISCOTTO and diretto.vale(valore):
                        return UTENTE_DIRETTO
                return ""
            # dal login: l'amministratore lo scrive l'ingresso, dopo aver tolto quello che manda il browser
            u = (self.headers.get("X-Authentik-Username") or "").strip()
            # i nomi con cui lavora lo stack da solo non li puo' portare una persona
            return u if RE_UTENTE.match(u) and u not in (UTENTE_DIRETTO, UTENTE_DI_NOTTE, UTENTE_DI_GUARDIA) else ""

        def _pagina_accesso(self, nota: str = "") -> None:
            if accesso_aperto(servizio.imp) is None:
                dove = indirizzo_della_console(servizio.imp) or "l'indirizzo della console"
                corpo, codice = f"<p>L'accesso diretto è disattivato. Si entra dal login: {dove}</p>", 403
            else:
                # un errore sta sotto il pulsante, dove si e' appena premuto; una spiegazione sta sopra, prima di scrivere
                errore = f'<p class="no">{NOTE_ACCESSO[nota]}</p>' if nota in NOTE_DI_ERRORE else ""
                sopra = f'<p class="nota">{NOTE_ACCESSO[nota]}</p>' if nota in NOTE_ACCESSO and not errore else ""
                corpo, codice = MODULO_ACCESSO.replace("@@NOTA@@", errore).replace("@@SOPRA@@", sopra), 200
            self._manda(codice, PAGINA_ACCESSO.replace("@@CORPO@@", corpo).encode("utf-8"), "text/html; charset=utf-8")

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            if u.path == "/icona.svg":
                return self._manda(200, icona, "image/svg+xml")
            if u.path.startswith("/caratteri/"):
                # solo i file dell'elenco, cercati per nome: quello che arriva nell'indirizzo non diventa mai un percorso
                carattere = caratteri.get(u.path[len("/caratteri/"):])
                if carattere is None:
                    return self._manda(404, {"errore": "non trovato"})
                return self._manda(200, carattere, "font/woff2", tieni=GIORNI_DEI_CARATTERI * 86400)
            utente = self._utente()
            if not utente:
                if diretto is not None and u.path in ("/", "/index.html"):
                    return self._pagina_accesso((urllib.parse.parse_qs(u.query).get("errore") or [""])[0])
                return self._manda(403, {"errore": "accesso richiesto"})
            if u.path in ("/", "/index.html"):
                return self._manda(200, pagina, "text/html; charset=utf-8")
            if u.path == "/api/stato":
                return self._manda(200, servizio.stato(utente, diretto is not None))
            if u.path == "/api/esito":
                codice, risposta = servizio.esito((urllib.parse.parse_qs(u.query).get("id") or [""])[0])
                return self._manda(codice, risposta)
            if u.path == "/api/consegna":
                # scaricare consuma il file: lo puo' chiedere solo la pagina della console, non un collegamento qualsiasi
                origine = urllib.parse.urlsplit(self.headers.get("Origin") or "").netloc
                if self.headers.get("X-Takit-Console") != "1" or (origine and origine != self.headers.get("Host")):
                    return self._manda(403, {"errore": "richiesta non accettata"})
                gettone = (urllib.parse.parse_qs(u.query).get("id") or [""])[0]
                codice, risposta, file = servizio.apri_consegna(gettone)
                if codice != 200 or file is None:
                    return self._manda(codice, risposta)
                arrivato = False
                try:
                    self._manda_file(file, risposta["byte"], risposta["nome"])
                    arrivato = True
                except (OSError, ValueError):       # il collegamento e' caduto a meta' (anche ssl e tempo scaduto)
                    self.close_connection = True
                finally:
                    file.close()
                    servizio.consegnato(gettone, arrivato)
                return None
            self._manda(404, {"errore": "non trovato"})

        def do_POST(self):  # noqa: N802
            percorso = urllib.parse.urlsplit(self.path).path
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if n < 0 or n > LAVORO_MAX:
                return self._manda(413, {"errore": "richiesta non valida"})
            grezzo = self.rfile.read(n)
            # contro i siti che provano a far cliccare il browser dell'amministratore
            origine = urllib.parse.urlsplit(self.headers.get("Origin") or "").netloc
            if origine and origine != self.headers.get("Host"):
                return self._manda(403, {"errore": "richiesta non accettata"})
            if diretto is not None and percorso == "/accedi":
                password = (urllib.parse.parse_qs(grezzo.decode("utf-8", "replace")).get("password") or [""])[0]
                codice, gettone = diretto.entra(password, self.client_address[0])
                if codice == 200:
                    biscotto = f"{BISCOTTO}={gettone}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age={SESSIONE_ORE * 3600}"
                    return self._manda(303, b"", "text/plain", (("Location", "/"), ("Set-Cookie", biscotto)))
                return self._manda(303, b"", "text/plain", (("Location", "/?errore=" + ("2" if codice == 429 else "1")),))
            try:
                dati = json.loads(grezzo.decode("utf-8") or "null")
            except (ValueError, UnicodeDecodeError):
                return self._manda(400, {"errore": "richiesta non valida"})
            utente = self._utente()
            if not utente:
                return self._manda(403, {"errore": "accesso richiesto"})
            if self.headers.get("X-Takit-Console") != "1":
                return self._manda(403, {"errore": "richiesta non accettata"})
            if percorso == "/api/azione":
                codice, risposta = servizio.azione(dati, utente)
            elif percorso == "/api/accesso":
                codice, risposta = servizio.chiudi_accesso(utente, diretto is not None)
            elif percorso == "/api/visto":
                codice, risposta = servizio.visto(dati, utente)
            elif percorso == "/api/passo":
                codice, risposta = servizio.passo(dati, utente)
            else:
                codice, risposta = 404, {"errore": "non trovato"}
            self._manda(codice, risposta)

        def do_PUT(self):  # noqa: N802
            """Il caricamento di un file: il corpo della richiesta e' il file, cosi' com'e'."""
            u = urllib.parse.urlsplit(self.path)
            origine = urllib.parse.urlsplit(self.headers.get("Origin") or "").netloc
            utente = self._utente()
            try:
                lunga = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                lunga = 0
            if not utente or self.headers.get("X-Takit-Console") != "1" or (origine and origine != self.headers.get("Host")):
                self.close_connection = True       # il file non viene letto: si chiude e basta
                return self._manda(403, {"errore": "accesso richiesto"})
            if u.path not in ("/api/pacchetto", "/api/carica"):
                self.close_connection = True
                return self._manda(404, {"errore": "non trovato"})
            q = {k: (v or [""])[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if u.path == "/api/carica":         # il file di un pulsante che ne riceve uno (formato 11)
                codice, risposta = servizio.ricevi_file(q.get("modulo", ""), q.get("azione", ""), q.get("nome", ""), lunga,
                                                        self.rfile, utente)
            else:
                codice, risposta = servizio.ricevi_pacchetto(q.get("modulo", ""), q.get("nome", ""), lunga, self.rfile, utente)
            if codice != 200:
                self.close_connection = True
            self._manda(codice, risposta)

    return Gestore


class ServerCifrato(http.server.ThreadingHTTPServer):
    """Il server del secondo accesso: cifrato, e la stretta di mano avviene nel filo di chi si collega,
    cosi' un collegamento lento non blocca gli altri."""
    daemon_threads = True

    def __init__(self, indirizzo, gestore, contesto: ssl.SSLContext):
        self.contesto = contesto
        super().__init__(indirizzo, gestore)

    def finish_request(self, request, client_address):
        request.settimeout(15)
        try:
            cifrato = self.contesto.wrap_socket(request, server_side=True)
        except (OSError, ssl.SSLError):
            return
        super().finish_request(cifrato, client_address)


def server_diretto(imp: Impianto, servizio: Servizio, indirizzo: str = "0.0.0.0", porta: Optional[int] = None):
    contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contesto.minimum_version = ssl.TLSVersion.TLSv1_2
    contesto.load_cert_chain(os.path.join(imp.accesso, "cert.pem"), os.path.join(imp.accesso, "chiave.pem"))
    return ServerCifrato((indirizzo, imp.porta_diretta if porta is None else porta),
                         gestore_per(servizio, AccessoDiretto(imp)), contesto)


def guardia_accesso(imp: Impianto, servizio: Servizio, ogni: float = 3.0, ferma: Optional[threading.Event] = None) -> None:
    """Tiene la porta del secondo accesso aperta solo finche' l'accesso e' aperto: quando l'amministratore
    lo chiude la porta smette di ascoltare, quando lo riapre (con un comando sul server) riparte."""
    server = None
    while not (ferma and ferma.is_set()):
        aperto = accesso_aperto(imp) is not None
        if aperto and server is None:
            try:
                server = server_diretto(imp, servizio)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                print(f"accesso diretto in ascolto sulla porta {imp.porta_diretta}", flush=True)
            except (OSError, ssl.SSLError) as e:
                print(f"accesso diretto non avviato: {e}", flush=True)
                server = None
        elif not aperto and server is not None:
            server.shutdown()
            server.server_close()
            server = None
            print("accesso diretto disattivato", flush=True)
        time.sleep(ogni)
    if server is not None:
        server.shutdown()
        server.server_close()


def cmd_servi(imp: Impianto) -> int:
    for d in (LAVORI, TMP):
        os.makedirs(imp.p(*d), exist_ok=True)
    servizio = Servizio(imp)
    try:
        # a ogni avvio si chiede di rileggere le schede: dopo un aggiornamento la pagina non deve
        # mostrare per minuti la fotografia vecchia dei moduli
        servizio.accoda({"tipo": "stato"})
    except OSError:
        pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", imp.porta), gestore_per(servizio))
    server.daemon_threads = True
    threading.Thread(target=guardia_accesso, args=(imp, servizio), daemon=True).start()
    print(f"console takit {VERSIONE} in ascolto su 127.0.0.1:{imp.porta}, profilo {imp.profilo}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def password_debole(password: str) -> str:
    """Perche' una password scelta non va bene, oppure "" se va bene. La sceglie una persona, quindi qui
    si chiede il minimo che la tenga lontana da chi prova a indovinarla: lunghezza e niente di ovvio."""
    if len(password) < PASSWORD_MINIMA:
        return f"deve avere almeno {PASSWORD_MINIMA} caratteri"
    if len(password) > 200:
        return "deve avere al massimo 200 caratteri"
    if password != password.strip():
        return "non deve iniziare o finire con uno spazio"
    if len(set(password)) < 6:
        return "contiene troppe ripetizioni degli stessi caratteri"
    if any(x in password.lower() for x in PAROLE_OVVIE):
        return "non deve contenere parole ovvie come password, takit, admin o 12345"
    tipi = sum(bool(re.search(r, password)) for r in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"))
    if tipi < 3 and len(password) < 20:
        return "deve combinare almeno tre tipi tra minuscole, maiuscole, cifre e segni, oppure essere una frase di almeno 20 caratteri"
    return ""


def cmd_apri_accesso(imp: Impianto, chiedi=None) -> int:
    """Apre il secondo accesso. La password la sceglie l'amministratore, scrivendola due volte nel terminale:
    non viene mai mostrata, e sul server resta solo la sua impronta."""
    if chiedi is None:
        if not sys.stdin.isatty():
            print("ERRORE: questo comando va eseguito da un terminale: richiede l'impostazione di una password.")
            return 2
        chiedi = getpass.getpass
    print("== Accesso diretto alla console")
    print(f"  Impostare la password: almeno {PASSWORD_MINIMA} caratteri, non ovvia. Durante la digitazione non compare nulla: è normale.")
    password = ""
    for _ in range(3):
        prima = chiedi("  Password: ")
        perche = password_debole(prima)
        if perche:
            print(f"  ! Password non valida: {perche}.")
            continue
        if chiedi("  Ripetila: ") != prima:
            print("  ! Le due password non coincidono.")
            continue
        password = prima
        break
    if not password:
        print("ERRORE: password non impostata. L'accesso diretto resta invariato: rilanciare il comando.")
        return 1
    cert, chiave = os.path.join(imp.accesso, "cert.pem"), os.path.join(imp.accesso, "chiave.pem")
    if not (os.path.isfile(cert) and os.path.isfile(chiave)):
        os.makedirs(imp.accesso, mode=0o750, exist_ok=True)
        r = subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825",
                            "-subj", "/CN=takit-console", "-keyout", chiave, "-out", cert], capture_output=True)
        if r.returncode != 0:
            print("ERRORE: impossibile creare il certificato dell'accesso diretto (serve openssl).")
            return 1
        os.chmod(chiave, 0o640)
        os.chmod(cert, 0o644)
    sale = secrets.token_bytes(16)
    scrivi_json(imp.p(*ACCESSO), {"sale": sale.hex(), "impronta": impronta(password, sale), "aperto_il": int(time.time())})
    print("\n== In breve")
    print(f"✔ Attivato. Si entra da https://INDIRIZZO-DEL-SERVER:{imp.porta_diretta}/ con la password impostata.")
    print("! L'avviso del browser sul certificato è previsto. La password non viene salvata da nessuna parte: conservarla.")
    return 0


def cmd_chiudi_accesso(imp: Impianto) -> int:
    togli(imp.p(*ACCESSO))
    print("✔ Accesso diretto disattivato.")
    return 0


# --------------------------------------------------------------------------
# L'anteprima: la stessa pagina in un file solo, da aprire senza server
# --------------------------------------------------------------------------
def anteprima(imp: Impianto, utente: str = "anteprima") -> str:
    """La pagina con dentro lo stato di adesso. I pulsanti si vedono ma non fanno nulla."""
    stato = genera_stato(imp)
    stato.update(utente=utente, diretto=False, in_corso=None, in_coda=False, aggiorno=False,
                 guida=guida_dal_vivo(imp, [], None, {}), finale=guida_finale(imp, stato))
    esiti = {}
    for e in stato["esiti"]:
        for n in os.listdir(imp.p(*ESITI)):
            if n.endswith(f"-{e['id']}.json"):
                esiti[e["id"]] = leggi_json(imp.p(*ESITI, n), {})
    finto = json.dumps({"stato": stato, "esiti": esiti}, ensure_ascii=False).replace("</", "<\\/")
    icona = "data:image/svg+xml;base64," + base64.b64encode(leggi_icona()).decode("ascii")
    pagina = leggi_pagina().replace("/icona.svg", icona)
    # l'anteprima e' un file solo: anche i caratteri ci stanno dentro
    for nome, dati in leggi_caratteri().items():
        pagina = pagina.replace(f"/caratteri/{nome}", "data:font/woff2;base64," + base64.b64encode(dati).decode("ascii"))
    return pagina.replace("<script>", f"<script>window.STATO_FINTO={finto};</script>\n<script>", 1)


def main(argomenti: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Console takit: la pagina unica dello stack.")
    sotto = ap.add_subparsers(dest="comando", required=True)
    for nome, aiuto in (("servi", "il servizio web"), ("lavora", "esegue le richieste in coda"),
                        ("stato", "stampa lo stato che la pagina mostrerebbe"),
                        ("anteprima", "scrive la pagina in un file solo"),
                        ("notte", "le operazioni notturne: mette in coda le azioni che lo stack esegue automaticamente"),
                        ("guardia", "dopo un controllo della sorveglianza: mette in coda i ripristini dei moduli con anomalie"),
                        ("apri-accesso", "attiva l'accesso diretto: chiede di impostare la password"),
                        ("chiudi-accesso", "disattiva l'accesso diretto"),
                        ("prima-installazione", "su un server nuovo: i moduli necessari si installano automaticamente"),
                        ("scegli-password", "imposta la password del primo amministratore del login (akadmin)"),
                        ("chiedi", "per i programmi dei moduli: mette in coda un pulsante della console"),
                        ("assistente", "le richieste di pulsanti del connettore per Claude (modulo Assistente)")):
        c = sotto.add_parser(nome, help=aiuto)
        c.add_argument("--impianto", required=True, help="il file che dice profilo ed estensioni di questo server")
        if nome == "chiedi":
            c.add_argument("--modulo", required=True)
            c.add_argument("--azione", required=True)
            c.add_argument("--utente", required=True, help="chi l'ha chiesto, come lo dice il login")
        if nome == "lavora":
            c.add_argument("--sempre", action="store_true", help="resta in attesa di nuove richieste")
        if nome == "scegli-password":
            c.add_argument("--da-file", default="", help="per le prove automatiche: la password sta in questo file")
        if nome == "prima-installazione":
            c.add_argument("--ripristino", action="store_true",
                           help="il server viene rifatto da un backup: nessun modulo si installa da solo")
        if nome == "anteprima":
            c.add_argument("--esce", required=True, help="il file da scrivere")
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        return 2
    if a.comando == "servi":
        return cmd_servi(imp)
    if a.comando == "apri-accesso":
        return cmd_apri_accesso(imp)
    if a.comando == "chiudi-accesso":
        return cmd_chiudi_accesso(imp)
    if a.comando == "lavora":
        return cmd_lavora(imp, a.sempre)
    if a.comando == "prima-installazione":
        return cmd_prima_installazione(imp, ripristino=a.ripristino)
    if a.comando == "scegli-password":
        return cmd_scegli_password(imp, da_file=a.da_file)
    if a.comando == "notte":
        return cmd_notte(imp)
    if a.comando == "guardia":
        return cmd_guardia(imp)
    if a.comando == "chiedi":
        return cmd_chiedi(imp, a.modulo, a.azione, a.utente)
    if a.comando == "assistente":
        return cmd_assistente(imp)
    if a.comando == "stato":
        print(json.dumps(genera_stato(imp), ensure_ascii=False, indent=1))
        return 0
    with open(a.esce, "w", encoding="utf-8") as f:
        f.write(anteprima(imp))
    print(f"✔ anteprima scritta in {a.esce}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
