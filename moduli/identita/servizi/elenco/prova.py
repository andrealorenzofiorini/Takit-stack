"""Fa all'elenco di utenti e gruppi (LDAP) le stesse domande che gli fara' il TAK Server, con lo stesso
utente di servizio. Gira dentro il contenitore di Authentik, che ha gia' la libreria per parlare LDAP:
sul server non serve installare niente. La password arriva dall'ambiente (P), non dalla riga di comando.

Stampa una riga sola, che legge servizi/elenco/controlla.sh:
  PRONTO <utenti> <gruppi che iniziano con tak_, separati da una virgola>
  NON-RISPONDE <motivo>      il contenitore dell'elenco non risponde
  RIFIUTATO <motivo>         risponde, ma non accetta l'utente di servizio
  SOLO-SE-STESSO             lo accetta, ma non gli lascia leggere l'elenco intero
"""
import os
import sys

BASE = "dc=takldap"
UTENTE = "cn=adm_ldapservice,ou=users," + BASE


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
        utenti = [str(v.cn) for v in collegamento.entries]
        collegamento.search("ou=groups," + BASE, "(objectClass=group)", attributes=["cn"])
        gruppi = sorted(str(v.cn) for v in collegamento.entries)
    except Exception as e:
        print(f"NON-RISPONDE {type(e).__name__} mentre leggevo l'elenco")
        return 4
    finally:
        try:
            collegamento.unbind()
        except Exception:
            pass
    if len(utenti) < 2:              # chi non puo' leggere tutto vede soltanto se' stesso
        print("SOLO-SE-STESSO")
        return 6
    canali = [g.replace("\n", " ") for g in gruppi if g.lower().startswith("tak_")]
    print(f"PRONTO {len(utenti)} " + ", ".join(canali))
    return 0


if __name__ == "__main__":
    sys.exit(main())
