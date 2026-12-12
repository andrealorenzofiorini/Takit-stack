#!/usr/bin/env python3
"""L'accesso al registro delle immagini di ICARO (ghcr.io, privato) per i pulsanti dell'Hub di ICARO.

  registro.py accesso    "Accesso alle immagini di ICARO": riceve sull'ingresso il nome utente GitHub e il token,
                         prova il token, prova le immagini e salva i due segreti. Il token deve essere "classic" e
                         avere il solo permesso read:packages: e' l'unico tipo che il registro di GitHub accetta, e un
                         token che puo' fare di piu' non deve stare su un server.
  registro.py versioni   "Versioni di ICARO pubblicate": quali versioni il registro fa leggere, quale e' in uso e
                         quali questo stack conosce. Di notte (TAKIT_DI_NOTTE=1) non scrive niente, tranne quando c'e'
                         da dire qualcosa una volta sola: l'accesso che non va piu', il token che scade entro 30 giorni.
                         Lo dice anche per email, con la posta dello stack. Le versioni nuove le annuncia il controllo
                         degli aggiornamenti dello stack (voce "versione" della scheda), che le fa anche installare.

Usa solo la libreria di Python. Il token non compare mai sullo schermo. Le versioni si leggono con
strumenti/registri.py, lo stesso pezzo che usa il controllo degli aggiornamenti.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.environ.get("TAKIT_RADICE") or os.path.normpath(os.path.join(QUI, "..", "..", ".."))
REGISTRO = os.environ.get("TAKIT_HUB_ICARO_REGISTRO") or "ghcr.io/drmauro82"
HOST, _, PROPRIETARIO = REGISTRO.partition("/")
URL_REGISTRO = (os.environ.get("TAKIT_HUB_ICARO_REGISTRO_URL") or f"https://{HOST}").rstrip("/")
URL_GITHUB = (os.environ.get("TAKIT_HUB_ICARO_API_GITHUB") or "https://api.github.com").rstrip("/")
IMMAGINE = "icaro-hub-api"        # le tre immagini escono insieme: per sapere le versioni basta guardarne una
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
import registri  # noqa: E402
RE_UTENTE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
RE_TOKEN = re.compile(r"^ghp_[A-Za-z0-9]{30,250}$")
RE_VERSIONE = registri.RE_VERSIONE
PERMESSI_GIUSTI = {"read:packages"}
GIORNI_DI_AVVISO = 30


class Errore(Exception):
    pass


chiave = registri.chiave


def chiedi(url: str, intestazioni: dict):
    """(codice, intestazioni, corpo JSON o None). Alza OSError se il server non si raggiunge."""
    richiesta = urllib.request.Request(url, headers=dict({"User-Agent": "takit-stack"}, **intestazioni))
    try:
        with urllib.request.urlopen(richiesta, timeout=20) as r:
            corpo, codice, testa = r.read(2_000_000), r.status, r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.headers, None
    try:
        return codice, testa, json.loads(corpo.decode("utf-8"))
    except ValueError:
        return codice, testa, None


motivo = registri.motivo


def il_token(utente: str, token: str):
    """Di chi e' il token, che permessi ha, quando scade (datetime o None). Errore se GitHub non lo accetta."""
    try:
        codice, testa, corpo = chiedi(f"{URL_GITHUB}/user", {"Authorization": f"token {token}",
                                                             "Accept": "application/vnd.github+json"})
    except OSError as e:
        raise Errore(f"non raggiungo GitHub ({motivo(e)}): riprova tra qualche minuto")
    if codice == 401:
        raise Errore("GitHub non accetta questo token: e' sbagliato, scaduto o revocato")
    if codice != 200 or not isinstance(corpo, dict):
        raise Errore(f"GitHub ha risposto {codice} invece di dire di chi e' il token")
    permessi = {p.strip() for p in str(testa.get("X-OAuth-Scopes") or "").split(",") if p.strip()}
    scade = None
    testo = str(testa.get("GitHub-Authentication-Token-Expiration") or "").strip()
    try:
        scade = datetime.strptime(testo[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc) if testo else None
    except ValueError:
        scade = None
    return str(corpo.get("login") or ""), permessi, scade


def versioni_pubblicate(utente: str, token: str):
    """Le versioni (X.Y.Z) delle immagini di ICARO che questo token fa leggere, dalla piu' vecchia; None se il registro
    non le fa leggere (versione non pubblicata, o lettura non data). Errore se il registro non si raggiunge."""
    try:
        return registri.versioni(f"{HOST}/{PROPRIETARIO}/{IMMAGINE}", utente, token, base=URL_REGISTRO)
    except registri.Errore as e:
        raise Errore(str(e))


def quando(d: datetime) -> str:
    return d.strftime("%d/%m/%Y")


def leggi(percorso: str) -> str:
    try:
        with open(percorso, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def scrivi(percorso: str, testo: str) -> None:
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo + "\n")


def versioni_in_elenco(percorso: str) -> set:
    try:
        with open(percorso, encoding="utf-8") as f:
            return {r.split()[0] for r in f if r.strip() and not r.startswith("#") and RE_VERSIONE.match(r.split()[0])}
    except OSError:
        return set()


def segreti() -> dict:
    trovati = {}
    try:
        with open(os.environ["TAKIT_SEGRETI"], encoding="utf-8") as f:
            for riga in f:
                nome, uguale, valore = riga.rstrip("\n").partition("=")
                if uguale and nome.startswith("HUB_ICARO_REGISTRO_"):
                    trovati[nome] = valore
    except (KeyError, OSError):
        pass
    return trovati


def esci(codice: int, riga: str) -> int:
    print("== In breve")
    print(("✔ " if codice == 0 else "ERRORE: ") + riga)
    return codice


def accesso() -> int:
    righe = sys.stdin.read().split("\n") + ["", ""]
    utente, token = righe[0].strip(), righe[1].strip()
    if not RE_UTENTE.match(utente):
        return esci(1, "il nome utente GitHub non e' scritto bene: e' quello con cui entri in GitHub, senza @.")
    if token.startswith("github_pat_"):
        return esci(1, "questo e' un token \"fine-grained\": il registro delle immagini di GitHub accetta solo i token "
                       "\"classic\". In GitHub: Settings, Developer settings, Personal access tokens, Tokens (classic), "
                       "con il solo permesso read:packages.")
    if not RE_TOKEN.match(token):
        return esci(1, "non sembra un token classic di GitHub (inizia con ghp_). Incollalo intero, senza spazi.")
    print("== Il token")
    try:
        chi, permessi, scade = il_token(utente, token)
    except Errore as e:
        return esci(1, str(e) + ".")
    if chi.lower() != utente.lower():
        return esci(1, f"il token e' dell'utente {chi or '?'}, non di {utente}.")
    troppi = sorted(permessi - PERMESSI_GIUSTI)
    if troppi:
        return esci(1, f"questo token puo' fare piu' del necessario ({', '.join(troppi)}). Su un server deve stare un token che "
                       "puo' solo leggere le immagini: creane uno nuovo con il solo permesso read:packages, e cancella questo "
                       "in GitHub se non ti serve.")
    if "read:packages" not in permessi:
        return esci(1, "al token manca il permesso read:packages: senza, le immagini non si scaricano.")
    print(f"  ✔ token di {chi}, che puo' solo leggere le immagini (read:packages)")
    if scade:
        print(f"  ✔ scade il {quando(scade)}: un mese prima la console lo dice, e allora se ne crea uno nuovo")
    else:
        print("  ! non ha una scadenza: se il server venisse violato resterebbe buono finche' non lo cancelli in GitHub")
    print("== Le immagini di ICARO")
    try:
        versioni = versioni_pubblicate(chi, token)
    except Errore as e:
        versioni = None
        print(f"  ! {e}")
    if versioni:
        print("  ✔ si leggono. Versioni pubblicate: " + ", ".join(versioni[-10:]))
    elif versioni == []:
        print("  ! si leggono, ma il gestore di ICARO non ha ancora pubblicato nessuna versione")
    else:
        print(f"  ! non si leggono ancora: o il gestore di ICARO non ha ancora pubblicato una versione, o non ha dato a {chi}")
        print("    la lettura delle immagini (icaro-hub-api, icaro-hub-worker, icaro-hub-edge). Il token lo salvo lo stesso:")
        print("    all'installazione la prova si rifa'.")
    from impianto import cambia_segreti, leggi_impianto  # noqa: E402
    try:
        cambia_segreti(leggi_impianto(os.environ["TAKIT_IMPIANTO"]),
                       {"HUB_ICARO_REGISTRO_UTENTE": chi, "HUB_ICARO_REGISTRO_TOKEN": token})
    except (KeyError, OSError, ValueError) as e:
        return esci(1, f"non riesco a salvare l'accesso tra i segreti ({motivo(e)}).")
    return esci(0, "accesso alle immagini di ICARO salvato tra i segreti di questo server.")


def versioni() -> int:
    notte = os.environ.get("TAKIT_DI_NOTTE") == "1"
    cartella = os.path.join(os.environ["TAKIT_DATI"], "hub-icaro")
    in_uso = leggi(os.path.join(cartella, "versione-in-uso"))
    s = segreti()
    utente, token = s.get("HUB_ICARO_REGISTRO_UTENTE", ""), s.get("HUB_ICARO_REGISTRO_TOKEN", "")
    if not (utente and token):
        return 0 if notte else esci(1, "manca l'accesso alle immagini: premi prima \"Accesso alle immagini di ICARO\".")
    try:
        pubblicate = versioni_pubblicate(utente, token)
    except Errore as e:
        return 0 if notte else esci(1, str(e) + ".")
    provate = versioni_in_elenco(os.environ.get("TAKIT_HUB_ICARO_PROVATE") or os.path.join(QUI, "versioni-provate.txt"))
    viste = versioni_in_elenco(os.path.join(cartella, "versioni-viste.txt"))
    if notte:
        return di_notte(cartella, in_uso, pubblicate, utente, token)
    print("== Versioni di ICARO")
    if pubblicate is None:
        return esci(1, f"il registro non fa leggere le immagini di ICARO a {utente}: o il gestore non ha ancora pubblicato "
                       "una versione, o non gli ha dato la lettura. Se il token e' scaduto, rifai \"Accesso alle immagini "
                       "di ICARO\".")
    if not pubblicate:
        return esci(0, "il gestore di ICARO non ha ancora pubblicato nessuna versione.")
    for v in pubblicate[-12:]:
        note = [n for n, si in (("in uso", v == in_uso), ("lo stack la conosce", v in provate),
                                ("gia' installata qui", v in viste and v != in_uso)) if si]
        print(f"  {v}" + (f"  ({', '.join(note)})" if note else ""))
    ultima = pubblicate[-1]
    if in_uso and chiave(ultima) > chiave(in_uso):
        conosciute = sorted((v for v in provate if chiave(v) > chiave(in_uso)), key=chiave)
        if conosciute:
            print(f"  Per passare alla {conosciute[-1]}: nella pagina dell'Hub di ICARO, \"Aggiorna alla {conosciute[-1]}\" (compare")
            print("  dopo il controllo degli aggiornamenti, che lo stack fa ogni notte). Prima di cambiare mette da parte il database.")
        if ultima not in provate:
            print(f"  La {ultima} questo stack non la conosce ancora: si potra' installare dopo l'aggiornamento dello stack che la")
            print("  aggiunge, quando chi cura lo stack l'avra' provata.")
        return esci(0, f"e' uscita la versione {ultima} di ICARO (in uso la {in_uso}).")
    return esci(0, f"in uso la {in_uso}, l'ultima pubblicata." if in_uso else f"l'ultima pubblicata e' la {ultima}.")


def di_notte(cartella: str, in_uso: str, pubblicate, utente: str, token: str) -> int:
    """Una riga solo quando c'e' qualcosa da dire, e una volta sola per ogni cosa: niente avvisi ripetuti ogni notte.
    Le versioni nuove non sono qui: le annuncia il controllo degli aggiornamenti dello stack, anche per email."""
    if not in_uso or not os.path.isdir(cartella):
        return 0
    righe = []
    senza = os.path.join(cartella, "accesso-perso")
    if pubblicate is None:
        if not os.path.exists(senza):
            righe.append(f"Il registro non fa piu' leggere le immagini di ICARO a {utente}: token scaduto o revocato, o lettura "
                         "tolta. L'Hub continua a funzionare; per gli aggiornamenti rifai \"Accesso alle immagini di ICARO\".")
            scrivi(senza, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    elif os.path.exists(senza):
        os.unlink(senza)
    try:
        _, _, scade = il_token(utente, token)
    except Errore:
        scade = None
    avvisata = os.path.join(cartella, "scadenza-annunciata")
    if scade and (scade - datetime.now(timezone.utc)).days < GIORNI_DI_AVVISO and leggi(avvisata) != scade.isoformat():
        righe.append(f"Il token per le immagini di ICARO scade il {quando(scade)}. Creane uno nuovo in GitHub (classic, solo "
                     "read:packages) e rifai \"Accesso alle immagini di ICARO\". L'Hub non si ferma: senza token non si aggiorna.")
        scrivi(avvisata, scade.isoformat())
    for r in righe:
        print(r)
    if righe:
        manda_per_email(righe)
    return 0


def manda_per_email(righe) -> None:
    """Gli stessi avvisi agli amministratori, con la posta dello stack (se e' impostata, e se gli avvisi non sono in
    pausa). Non ferma niente se non riesce: l'avviso resta nella console."""
    try:
        from impianto import leggi_impianto  # noqa: E402
        import posta  # noqa: E402
        imp = leggi_impianto(os.environ["TAKIT_IMPIANTO"])
        if not imp.posta:
            return
        testo = "\n\n".join(righe) + "\n\nL'Hub di ICARO continua a funzionare: questi avvisi riguardano solo i suoi aggiornamenti.\n"
        esito = posta.manda_per_un_modulo(imp, json.dumps({"oggetto": f"takit {imp.dominio or ''}: Hub di ICARO, accesso alle immagini".replace("  ", " "),
                                                          "testo": testo}))
        if esito.get("esito") == "mandato":
            print("(mandato anche per email agli amministratori)")
    except (KeyError, OSError, ValueError, ImportError):
        pass


if __name__ == "__main__":
    comandi = {"accesso": accesso, "versioni": versioni}
    if len(sys.argv) != 2 or sys.argv[1] not in comandi:
        print("uso: registro.py accesso|versioni", file=sys.stderr)
        sys.exit(2)
    sys.exit(comandi[sys.argv[1]]())
