"""Le domande che lo stack fa al login, fatte alla copia di prova di una versione nuova di Authentik (23/11/2026).

Gira dentro il contenitore della copia e usa solo la libreria standard di Python. Dall'ambiente legge CHIAVE (la chiave
della gestione, la stessa del portale e dello stack), ATTESO (l'indirizzo pubblico del login) e ATTESA (quanti secondi
aspettare che la copia applichi i file dello stack). Stampa una riga sola, che legge prova-versione.sh:
  OK                    la versione nuova fa quello che lo stack le chiede
  NO <motivo>           non lo fa: non e' compatibile
  ASPETTA <motivo>      non si e' capito (per esempio non risponde): la prova non vale
"""
import json
import os
import time
import urllib.error
import urllib.request

QUI = "http://localhost:9000/api/v3/"


def chiedi(percorso: str) -> dict:
    domanda = urllib.request.Request(QUI + percorso, headers={"Authorization": "Bearer " + os.environ["CHIAVE"],
                                                              "Accept": "application/json"})
    with urllib.request.urlopen(domanda, timeout=20) as risposta:
        return json.loads(risposta.read(4000000).decode())


def file_dello_stack(fine: float) -> str:
    """Aspetta che la copia applichi i file dello stack (li applica il worker, all'avvio). "" se sono applicati."""
    ultimo = "nessuna risposta dal login"
    while True:
        try:
            stati = {str(f.get("path")): str(f.get("status")) for f in chiedi("managed/blueprints/?page_size=200").get("results", [])
                     if str(f.get("path", "")).startswith("takit/")}
            male = {p: s for p, s in stati.items() if s not in ("successful", "warning")}
            if stati and not male:
                return ""
            ultimo = ", ".join(f"{p} {s}" for p, s in sorted(male.items())) or "nessun file dello stack"
        except urllib.error.HTTPError as e:
            ultimo = f"il login risponde {e.code}"
        except Exception as e:  # noqa: BLE001 - qui ogni guasto vuol dire "non ancora"
            ultimo = type(e).__name__
        if time.time() > fine:
            return ultimo[:160]
        time.sleep(10)


def main() -> str:
    fine = time.time() + int(os.environ.get("ATTESA", "600"))
    non_applicati = file_dello_stack(fine)
    if non_applicati:
        return "NO non applica i file dello stack (" + non_applicati + ")"
    percorso = ""
    try:
        percorso = "core/users/me/"
        if not (chiedi(percorso).get("user") or {}).get("is_superuser"):
            return "NO la chiave della gestione non è più di un amministratore: il portale non potrebbe gestire utenti e gruppi"
        percorso = "admin/settings/"
        impostazioni = chiedi(percorso)
        if "base_url" in impostazioni and str(impostazioni.get("base_url") or "").rstrip("/") != os.environ["ATTESO"]:
            return "NO nelle impostazioni non c'è l'indirizzo pubblico del login (" + (str(impostazioni.get("base_url") or "") or "vuoto")[:80] + ")"
        percorso = "providers/ldap/?page_size=50"
        elenco = [p for p in chiedi(percorso).get("results", []) if p.get("name") == "takit-elenco"]
        if not elenco:
            return "NO non c'è più l'elenco takit-elenco che legge il TAK Server"
        if (elenco[0].get("bind_mode"), elenco[0].get("search_mode")) != ("cached", "cached"):
            return "NO l'elenco non lavora più dalla sua memoria: con il TAK Server acceso il login andrebbe in sovraccarico"
    except urllib.error.HTTPError as e:
        # una domanda dello stack a cui la versione nuova risponde con un errore: e' cambiato qualcosa che lo stack usa
        return f"NO alla domanda dello stack {percorso.split('?')[0]} risponde {e.code}"
    except Exception as e:  # noqa: BLE001
        return f"ASPETTA il login non risponde ({type(e).__name__})"
    return "OK"


if __name__ == "__main__":
    print(main())
