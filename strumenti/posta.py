#!/usr/bin/env python3
"""Posta di servizio: gli avvisi dello stack mandati direttamente al fornitore di posta.

Non passa da nessun altro programma del server: apre un collegamento cifrato con il fornitore scritto nel
file dell'impianto (voce "posta") e consegna l'email. Nome utente e password stanno tra i segreti
(POSTA_UTENTE, POSTA_PASSWORD), non nel file dell'impianto.

Uso
  posta.py prova --impianto FILE      manda un'email di prova
  posta.py stato --impianto FILE      dice com'e' andato l'ultimo invio
  posta.py imposta --impianto FILE    scrive le impostazioni della posta: le legge dall'ingresso, una per riga
                                      (server, porta, nome utente, password o chiave, mittente, destinatari);
                                      prima manda un'email di prova, e se non parte non cambia niente
  posta.py manda --impianto FILE      manda un avviso di un modulo (oggi la rete radio, mesh2tak): legge dall'ingresso
                                      {"oggetto": ..., "testo": ...} in JSON e scrive com'e' andata in una riga JSON
                                      {"esito": "mandato" | "nessuno" | "pausa" | "errore", "dettaglio": ...}.
                                      "nessuno": la posta non e' impostata; "pausa": gli avvisi sono in pausa
                                      (pagina Sorveglianza). Esce con 0 anche quando non parte: com'e' andata lo dice la riga

Solo libreria standard di Python.
"""
import argparse
import json
import os
import re
import smtplib
import socket
import ssl
import sys
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Dict, List, Optional, Tuple

from impianto import (RE_EMAIL, RE_OSPITE, RE_SEGRETO_SICURO, Impianto, cambia_segreti, leggi_impianto, leggi_json,
                      leggi_segreti, riscrivi, scrivi, scrivi_json, togli, togli_segreti)

ULTIMO = ("posta.json",)
# (5/12/2026) I moduli i cui programmi mandano email da soli e prendono la posta dello stack solo quando si installano:
# il login (Authentik: "Password dimenticata?") e il portale (TAK Portal: Locate, l'email ai nuovi utenti, gli avvisi
# sulle richieste di accesso). Quando la posta cambia, la console ne rifa' l'installazione da sola. Gli altri moduli
# che mandano avvisi passano da qui (posta.py manda) e leggono la posta di adesso a ogni email.
CHI_LA_PRENDE_INSTALLANDOSI = ("identita", "portale")


def rifai_chi_la_prende(imp: Impianto) -> List[Tuple[str, str]]:
    """Mette in coda "Aggiorna l'installazione" dei moduli di CHI_LA_PRENDE_INSTALLANDOSI installati e accesi, come la
    premerebbe lo stack da solo. Restituisce [(modulo, nome che si vede nella console)]."""
    try:
        console_qui = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "console")
        if console_qui not in sys.path:
            sys.path.insert(0, console_qui)
        import piano
        import takit_console as console     # qui e non in cima: la console usa gia' questo file
        from impianto import carica_stack, leggi_installati, moduli_in_uso
        s = carica_stack(imp)
        if s.errori:
            return []
        installati = leggi_installati(imp)
        quali = [mid for mid in piano.ordine(moduli_in_uso(s, imp), s.moduli)
                 if mid in CHI_LA_PRENDE_INSTALLANDOSI and mid in s.moduli and (installati.get(mid) or {}).get("acceso")]
        return [(mid, s.moduli[mid]["nome"]) for mid in console.rifai_da_soli(imp, quali)]
    except Exception as e:      # noqa: BLE001 - la posta e' gia' salvata: questo e' un di piu'
        print(f"! Impossibile riavviare login e portale con la nuova posta ({type(e).__name__}): nelle loro pagine "
              "premere \"Aggiorna l'installazione\".")
        return []


def detto_dei_rifatti(rifatti: List[Tuple[str, str]], tolta: bool = False) -> None:
    """Le due righe su login e portale, dopo "Configura la posta" o "Disattiva la posta"."""
    if not rifatti:
        return
    nomi, piu = " e ".join(nome for _, nome in rifatti), len(rifatti) > 1
    if tolta:
        cosa = "smettono di usarla" if piu else "smette di usarla"
    else:
        cosa = "la usano anche loro, per le proprie email" if piu else "la usa anche questo modulo, per le proprie email"
    print(f"✔ {nomi}: {cosa}. La console ne ripete ora automaticamente l'installazione.")
    if any(mid == "identita" for mid, _ in rifatti):
        print("! Per un paio di minuti il login non risponde: chi accede in quel momento deve riprovare dopo.")


def manda(imp: Impianto, oggetto: str, testo: str, segreti: Optional[Dict[str, str]] = None) -> Tuple[bool, str]:
    """Manda un'email ai destinatari dell'impianto. Restituisce (riuscito, che cosa e' successo)."""
    esito = _manda(imp, oggetto, testo, leggi_segreti(imp) if segreti is None else segreti)
    try:
        scrivi_json(imp.p(*ULTIMO), {"quando": int(time.time()), "riuscito": esito[0], "esito": esito[1],
                                     "oggetto": oggetto[:120]}, 0o600)
    except OSError:
        pass
    return esito


def _manda(imp: Impianto, oggetto: str, testo: str, segreti: Dict[str, str]) -> Tuple[bool, str]:
    c = imp.posta
    if not c:
        return False, "la posta non è configurata: nella pagina \"Posta di servizio\" premere \"Configura la posta\""
    utente, parola = segreti.get("POSTA_UTENTE"), segreti.get("POSTA_PASSWORD")
    if c["sicurezza"] != "nessuna" and not (utente and parola):
        return False, "mancano nome utente e password del fornitore: nella pagina \"Posta di servizio\" premere \"Configura la posta\""
    return consegna(c, utente, parola, oggetto, testo)


def in_parole(e: Exception, c: dict) -> str:
    """Perche' la consegna non e' riuscita, detto in modo che si capisca che cosa correggere."""
    if isinstance(e, socket.gaierror):
        return "non esiste un server con questo nome (verificare come è scritto)"
    if isinstance(e, ssl.SSLCertVerificationError):
        return "il certificato del server non è valido per quel nome"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return f"il server non risponde sulla porta {c['porta']} (tempo scaduto)"
    if isinstance(e, ConnectionRefusedError):
        return f"il server non accetta collegamenti sulla porta {c['porta']}"
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "il fornitore non accetta l'indirizzo mittente: deve essere tra quelli verificati presso il fornitore"
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "il fornitore ha rifiutato tutti i destinatari"
    if isinstance(e, ssl.SSLError):
        return "il collegamento cifrato non riesce (con la porta 465 la cifratura è immediata, con le altre successiva: verificare la porta)"
    return str(e)[:200]


def consegna(c: dict, utente: Optional[str], parola: Optional[str], oggetto: str, testo: str) -> Tuple[bool, str]:
    """Consegna un'email al fornitore con queste impostazioni (quelle dell'impianto, o quelle che si stanno provando)."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = c["mittente"], ", ".join(c["destinatari"]), oggetto
    msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid(domain=c["mittente"].split("@")[1])
    msg.set_content(testo)
    # Le intestazioni si scrivono su una riga sola (fino a 998 caratteri, il limite delle email): con il limite di
    # fabbrica, 78, Python 3.10 e 3.11 spezzano certi oggetti lunghi subito dopo "Subject:", e l'oggetto arriva con
    # uno spazio davanti (visto il 24/11/2026 con "dopo l'aggiornamento dello stack"). Il testo resta codificato
    # com'era: il modo lo ha gia' scelto set_content, con il limite di fabbrica.
    msg.policy = msg.policy.clone(max_line_length=998)
    try:
        if c["sicurezza"] == "ssl":
            k = smtplib.SMTP_SSL(c["server"], c["porta"], timeout=20, context=ssl.create_default_context())
        else:
            k = smtplib.SMTP(c["server"], c["porta"], timeout=20)
        with k:
            if c["sicurezza"] == "starttls":
                k.starttls(context=ssl.create_default_context())
            if utente and parola:
                k.login(utente, parola)
            rifiutati = k.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        return False, f"{c['server']} non accetta nome utente e password"
    except (OSError, smtplib.SMTPException) as e:
        return False, f"consegna a {c['server']} non riuscita: {in_parole(e, c)}"
    if rifiutati:
        return False, f"{c['server']} ha rifiutato {len(rifiutati)} destinatari"
    quanti = len(c["destinatari"])
    return True, f"consegnata a {c['server']} per {quanti} " + ("destinatario" if quanti == 1 else "destinatari")


CAMPI_DA_SCRIVERE = ("Server del fornitore", "Porta", "Nome utente del fornitore", "Password o chiave del fornitore",
                     "Indirizzo mittente", "Destinatari degli avvisi")


def imposta(percorso: str, imp: Impianto, righe: List[str]) -> int:
    """Scrive le impostazioni della posta. Prima le prova, mandando un'email: se non parte non cambia niente,
    cosi' un errore di battitura non toglie una posta che funzionava."""
    righe = [r.strip() for r in righe[:len(CAMPI_DA_SCRIVERE)]]
    if len(righe) < len(CAMPI_DA_SCRIVERE) or not all(righe):
        print("ERRORE: dati mancanti: servono " + ", ".join(CAMPI_DA_SCRIVERE).lower() + ".")
        return 2
    server, porta, utente, parola, mittente, destinatari = righe
    server, difetti = server.lower(), []
    if not RE_OSPITE.match(server) or "." not in server:
        difetti.append("Server del fornitore: deve essere un indirizzo come smtp-relay.brevo.com")
    if not porta.isdigit() or not 1 <= int(porta) <= 65535:
        difetti.append("Porta: deve essere un numero (di solito 587)")
    for nome, valore in (("Nome utente del fornitore", utente), ("Password o chiave del fornitore", parola)):
        if not RE_SEGRETO_SICURO.match(valore):
            difetti.append(f"{nome}: può contenere solo lettere senza accento, cifre e i segni . _ ~ + = @ : / -  "
                           "(se contiene altri segni, richiedere al fornitore una chiave dedicata all'invio della posta)")
    if not RE_EMAIL.match(mittente):
        difetti.append("Indirizzo mittente: deve essere un indirizzo email")
    a_chi = [x for x in re.split(r"[,;\s]+", destinatari) if x]
    if not 1 <= len(a_chi) <= 10 or not all(RE_EMAIL.match(x) for x in a_chi):
        difetti.append("Destinatari degli avvisi: da uno a dieci indirizzi email, separati da una virgola")
    print("== In breve")
    if difetti:
        for d in difetti:
            print(f"ERRORE: {d}.")
        print("  Nessuna modifica.")
        return 1
    nuova = {"server": server, "porta": int(porta), "sicurezza": "ssl" if int(porta) == 465 else "starttls",
             "mittente": mittente, "destinatari": a_chi}
    come_era = "restano le impostazioni precedenti" if imp.posta else "la posta resta da configurare"
    dove = imp.dominio or "questo server"
    riuscito, esito = consegna(nuova, utente, parola, f"takit {dove}: la posta è configurata",
                               "Questa è l'email di prova inviata dalla console takit durante la configurazione della posta.\n\n"
                               f"Da ora gli avvisi di {dove} vengono inviati a: {', '.join(a_chi)}.\n"
                               "Arrivano quando un modulo smette di rispondere o torna a funzionare, quando lo stack esegue un "
                               "ripristino automatico, quando le operazioni notturne hanno qualcosa da segnalare (per esempio "
                               "un certificato in scadenza), quando un backup è da verificare e quando escono aggiornamenti.\n")
    if not riuscito:
        print(f"ERRORE: invio dell'email di prova non riuscito: {esito}.")
        if "non accetta nome utente e password" in esito:
            print("  Nome utente e chiave sono quelli rilasciati dal fornitore per l'invio della posta (pagina \"SMTP\"), "
                  "non quelli di accesso al suo sito.")
        print(f"  Nessuna modifica: {come_era}.")
        return 1
    # la prova e' riuscita: adesso si scrive. Prima i segreti, poi il file dell'impianto, ricontrollato prima di metterlo al suo posto
    try:
        with open(percorso, encoding="utf-8") as f:
            dati = json.load(f)
        dati["posta"] = nuova
        prova = f"{percorso}.prova-{os.getpid()}.json"
        scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
        try:
            leggi_impianto(prova)
        finally:
            togli(prova)
        cambia_segreti(imp, {"POSTA_UTENTE": utente, "POSTA_PASSWORD": parola})
        riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError) as e:
        print(f"ERRORE: l'email di prova è stata inviata, ma è stato impossibile salvare le impostazioni: {str(e)[:200]}.")
        return 1
    try:
        scrivi_json(imp.p(*ULTIMO), {"quando": int(time.time()), "riuscito": True, "esito": esito,
                                     "oggetto": "la posta è configurata"}, 0o600)
    except OSError:
        pass
    print(f"✔ Posta configurata: gli avvisi partono da {mittente} e arrivano a {', '.join(a_chi)}.")
    print(f"✔ Email di prova {esito}.")
    print("! Verificare che sia arrivata. Se dopo qualche minuto non è presente, controllare la posta indesiderata e, presso il "
          "fornitore, che l'indirizzo mittente sia tra quelli verificati: il fornitore può accettare un'email e poi non consegnarla.")
    detto_dei_rifatti(rifai_chi_la_prende(imp))
    return 0


def togli_la_posta(percorso: str, imp: Impianto) -> int:
    """Toglie la posta da questo server: lo stack non manda piu' email, e nome utente e chiave del fornitore non
    restano sul disco. E' il "togli" di un modulo aggiuntivo che non ha servizi da disinstallare."""
    print("== In breve")
    if not imp.posta:
        print("✔ La posta non era configurata: nulla da rimuovere.")
        return 0
    try:
        with open(percorso, encoding="utf-8") as f:
            dati = json.load(f)
        dati.pop("posta", None)
        prova = f"{percorso}.prova-{os.getpid()}.json"
        scrivi(prova, json.dumps(dati, ensure_ascii=False, indent=2) + "\n", 0o600)
        try:
            leggi_impianto(prova)
        finally:
            togli(prova)
        riscrivi(percorso, json.dumps(dati, ensure_ascii=False, indent=2) + "\n")
    except (OSError, ValueError) as e:
        print(f"ERRORE: impossibile modificare il file dell'impianto: {str(e)[:200]}. La posta resta invariata.")
        return 1
    print("✔ La posta è stata disattivata: da ora lo stack non invia più email.")
    try:
        togli_segreti(imp, ("POSTA_UTENTE", "POSTA_PASSWORD"))
        print("✔ Nome utente e chiave del fornitore non sono più su questo server.")
    except OSError as e:
        print(f"! Nome utente e chiave del fornitore sono rimasti nel file dei segreti ({str(e)[:120]}): non vengono più usati.")
    print("! Da ora un modulo fermo, un backup non riuscito o un certificato in scadenza sono visibili "
          "solo aprendo la console.")
    print("  Per riattivarla: \"Configura la posta\".")
    detto_dei_rifatti(rifai_chi_la_prende(imp), tolta=True)
    return 0


MANDA_MAX = 256 << 10


def manda_per_un_modulo(imp: Impianto, ingresso: str, adesso: Optional[float] = None) -> dict:
    """Un avviso che un modulo chiede di mandare agli amministratori, con la posta dello stack e rispettando la pausa
    degli avvisi della sorveglianza. Restituisce {"esito", "dettaglio"}."""
    try:
        d = json.loads(ingresso)
    except ValueError:
        d = None
    if (not isinstance(d, dict) or not isinstance(d.get("oggetto"), str) or not isinstance(d.get("testo"), str)
            or not 0 < len(d["oggetto"].strip()) <= 200 or len(d["testo"]) > 50000 or not d["oggetto"].isprintable()):
        return {"esito": "errore", "dettaglio": "richiesta non valida: servono oggetto (una riga) e testo"}
    if not imp.posta:
        return {"esito": "nessuno", "dettaglio": "la posta di servizio dello stack non e' impostata (console, Posta di servizio)"}
    import salute       # qui e non in cima: la sorveglianza usa gia' questo file
    fino = salute.pausa_fino(imp)
    if fino > (time.time() if adesso is None else adesso):
        return {"esito": "pausa", "dettaglio": "gli avvisi dello stack sono in pausa fino alle "
                                               + time.strftime("%H:%M", time.localtime(fino))}
    riuscito, esito = manda(imp, d["oggetto"].strip(), d["testo"])
    return {"esito": "mandato" if riuscito else "errore", "dettaglio": esito[:300]}


def main(argomenti=None) -> int:
    ap = argparse.ArgumentParser(description="Posta di servizio dello stack.")
    ap.add_argument("comando", choices=("prova", "stato", "imposta", "togli", "manda"))
    ap.add_argument("--impianto", required=True)
    a = ap.parse_args(argomenti)
    try:
        imp = leggi_impianto(a.impianto)
    except ValueError as e:
        print(f"ERRORE: {e}")
        return 2
    if a.comando == "manda":
        print(json.dumps(manda_per_un_modulo(imp, sys.stdin.read(MANDA_MAX)), ensure_ascii=False))
        return 0
    if a.comando == "togli":
        return togli_la_posta(a.impianto, imp)
    if a.comando == "imposta":
        return imposta(a.impianto, imp, sys.stdin.read().split("\n"))
    if a.comando == "prova":
        print("== Email di prova")
        riuscito, esito = manda(imp, f"takit {imp.dominio or ''}: email di prova".replace("  ", " "),
                                "Questa è un'email di prova inviata dalla console takit.\n"
                                "Se viene ricevuta, gli avvisi dello stack arrivano a destinazione.\n")
        print(f"✔ {esito}" if riuscito else f"ERRORE: {esito}")
        if imp.posta:
            print("== Impostazioni attuali")
            print(f"  - Fornitore: {imp.posta['server']}, porta {imp.posta['porta']}")
            print(f"  - Mittente: {imp.posta['mittente']}")
            print(f"  - Destinatari: {', '.join(imp.posta['destinatari'])}")
        if riuscito:
            print("== Note")
            print("  - \"Consegnata\" significa che il fornitore l'ha accettata. Se non arriva entro qualche minuto, controllare la "
                  "posta indesiderata e, presso il fornitore, che l'indirizzo mittente sia tra quelli verificati.")
        return 0 if riuscito else 1
    ultimo = leggi_json(imp.p(*ULTIMO))
    if not imp.posta:
        print("non configurata: gli avvisi non vengono inviati. Premere \"Configura la posta\"")
        return 1
    if not isinstance(ultimo, dict):
        print("configurata, nessuna email inviata finora")
        return 0
    print(("ultima email consegnata" if ultimo.get("riuscito") else "ultima email non consegnata") + ": "
          + str(ultimo.get("esito"))[:200])
    return 0 if ultimo.get("riuscito") else 1


if __name__ == "__main__":
    sys.exit(main())
