"""Fa all'elenco di utenti e gruppi (LDAP) le stesse domande che gli fara' il TAK Server, con lo stesso
utente di servizio. Gira dentro il contenitore di Authentik, che ha gia' la libreria per parlare LDAP:
sul server non serve installare niente. La password arriva dall'ambiente (P), non dalla riga di comando.

L'ultima riga che stampa e' l'esito, e la legge servizi/elenco/controlla.sh:
  PRONTO <utenti> <canali, separati da una virgola, ognuno con quanti utenti ha>
  NON-RISPONDE <motivo>      il contenitore dell'elenco non risponde
  RIFIUTATO <motivo>         risponde, ma non accetta l'utente di servizio
  SOLO-SE-STESSO             lo accetta, ma non gli lascia leggere l'elenco intero
Prima dell'esito, quando l'elenco ha accettato l'utente di servizio, una riga in piu' (9/12/2026):
  TEMPO <millesimi>          quanto dura un controllo di nome e password rifatto subito dopo il primo
Dice se l'elenco risponde davvero dalla sua memoria: dalla memoria un controllo dura pochi millesimi di secondo, senza
dura quanto un accesso completo dentro Authentik (sul server di prova, il 9/12/2026: da 840 a 1067). L'impostazione
"cached" non basta a saperlo: con Authentik 2026.11 l'elenco era impostato cosi' e la memoria la saltava.
"""
import os
import sys
import time

BASE = "dc=takldap"
UTENTE = "cn=adm_ldapservice,ou=users," + BASE
GRUPPI = ",ou=groups," + BASE
PREFISSO = "tak_"       # CoreConfig.xml del TAK Server: groupprefix="cn=tak_"


def nome_del_gruppo(voce) -> str:
    """Il nome di un gruppo, letto dal suo indirizzo nell'elenco (cn=<nome>,ou=groups,<radice>), non dalla sua
    voce "cn". Il TAK Server fa lo stesso: riconosce i canali dagli indirizzi dei gruppi di un utente
    (groupprefix e groupNameExtractorRegex). La voce "cn" non basta: TAK Portal scrive su ogni suo gruppo
    un'etichetta "CN" con il nome senza tak_, e l'elenco di Authentik la mostra al posto del nome (trovato
    sul server di prova il 18/11: il gruppo c'era, e questa prova diceva che non ce n'erano)."""
    indirizzo = str(getattr(voce, "entry_dn", "") or "")
    if indirizzo.lower().endswith(GRUPPI):
        indirizzo = indirizzo[:-len(GRUPPI)]
    if indirizzo.lower().startswith("cn="):
        return indirizzo[3:]
    try:
        return str(voce.cn)          # un elenco che non da' l'indirizzo: resta la voce
    except Exception:
        return ""


def quanti_utenti(voce) -> int:
    """Quanti utenti ha un gruppo (la sua voce "member"). Senza la voce, o se non si riesce a leggerla: -1."""
    try:
        voci = voce.entry_attributes_as_dict
    except Exception:
        return -1
    for nome, valori in voci.items():
        if str(nome).lower() == "member":
            valori = valori if isinstance(valori, (list, tuple)) else [valori]
            return sum(1 for v in valori if ",ou=users," in str(v).lower())
    return 0


def tempo_di_un_controllo(Connection, Server, volte: int = 2) -> int:
    """I millesimi di secondo di un controllo di nome e password dell'utente di servizio, rifatto dopo che l'elenco lo
    ha gia' accettato una volta: il migliore di due, cosi' un intoppo non conta. -1 se non si riesce a misurare."""
    migliore = -1
    for _ in range(volte):
        try:
            collegamento = Connection(Server("takit-elenco", port=3389, connect_timeout=5), user=UTENTE,
                                      password=os.environ.get("P", ""), receive_timeout=40)
            inizio = time.monotonic()
            accettato = collegamento.bind()
            millesimi = int((time.monotonic() - inizio) * 1000)
        except Exception:
            return -1
        try:
            collegamento.unbind()
        except Exception:
            pass
        if not accettato:
            return -1
        migliore = millesimi if migliore < 0 else min(migliore, millesimi)
    return migliore


def main() -> int:
    try:
        from ldap3 import Connection, Server
    except Exception as e:          # non dovrebbe succedere: Authentik la usa per conto suo
        print(f"NON-RISPONDE manca la libreria LDAP nel contenitore di Authentik ({type(e).__name__})")
        return 3
    try:
        collegamento = Connection(Server("takit-elenco", port=3389, connect_timeout=5), user=UTENTE,
                                  password=os.environ.get("P", ""), receive_timeout=40)
        accettato = collegamento.bind()
    except Exception as e:
        print(f"NON-RISPONDE {type(e).__name__}")
        return 4
    if not accettato:
        print("RIFIUTATO " + str((collegamento.result or {}).get("description") or "senza motivo"))
        return 5
    try:
        collegamento.search("ou=users," + BASE, "(objectClass=user)", attributes=["cn"])
        utenti = len(collegamento.entries)
        try:
            collegamento.search("ou=groups," + BASE, "(objectClass=group)", attributes=["cn", "member"])
            gruppi = sorted((nome_del_gruppo(v), quanti_utenti(v)) for v in collegamento.entries)
        except Exception:
            # contare gli utenti e' un di piu': se l'elenco non da' la voce "member", i gruppi si leggono lo stesso
            collegamento.search("ou=groups," + BASE, "(objectClass=group)", attributes=["cn"])
            gruppi = sorted((nome_del_gruppo(v), -1) for v in collegamento.entries)
    except Exception as e:
        print(f"NON-RISPONDE {type(e).__name__} mentre leggevo l'elenco")
        return 4
    finally:
        try:
            collegamento.unbind()
        except Exception:
            pass
    millesimi = tempo_di_un_controllo(Connection, Server)
    if millesimi >= 0:
        print(f"TEMPO {millesimi}")
    if utenti < 2:                   # chi non puo' leggere tutto vede soltanto se' stesso
        print("SOLO-SE-STESSO")
        return 6
    canali = []
    for nome, quanti in gruppi:
        if not nome.lower().startswith(PREFISSO):       # il TAK Server confronta senza badare alle maiuscole
            continue
        # il nome del canale e' quello che resta dopo tak_, fino alla prima virgola: cosi' lo estrae il TAK Server
        canale = nome[len(PREFISSO):].split(",")[0].replace("\n", " ").strip() or nome
        if quanti >= 0:
            canale += f" ({quanti} utent{'e' if quanti == 1 else 'i'})"
        canali.append(canale)
    print(f"PRONTO {utenti} " + ", ".join(canali))
    return 0


if __name__ == "__main__":
    sys.exit(main())
