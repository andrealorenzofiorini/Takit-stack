"""Le regole della voce, senza Mumble e senza rete: chi e' una persona, in quali canali sta, con che nome compare, se il
suo certificato TAK vale. Le usa accessi.py; stanno a parte per poterle provare da sole.

Un canale della voce per ogni canale del TAK Server, cioe' per ogni gruppo "tak_..." del login:
  tak_NOME         sente e parla in NOME
  tak_NOME_READ    sente soltanto
  tak_NOME_WRITE   da solo non basta per entrare (in Mumble chi e' in un canale sente sempre): con _READ, parla
I suffissi sono quelli del TAK Server (CoreConfig.xsd, readGroupSuffix e writeGroupSuffix) e di TAK Portal.
"""
import hashlib
import re
from collections import namedtuple

BASE = "dc=takldap"
UTENTI, GRUPPI = "ou=users," + BASE, "ou=groups," + BASE
SERVIZIO = "adm_ldapservice"
SEPARATORE = "---"          # X Voice: <nominativo>---<telefono>VS1, e VS2 per il secondo tasto

# canali: {nome del canale: parla (vero o falso)}; cambiata: quando ha cambiato la password l'ultima volta (secondi)
Persona = namedtuple("Persona", "utente nominativo canali cambiata", defaults=(0,))


def primo(valore) -> str:
    if isinstance(valore, (list, tuple)):
        valore = valore[0] if valore else ""
    if isinstance(valore, bytes):
        valore = valore.decode("utf-8", "replace")
    return str(valore if valore is not None else "").strip()


def secondi(quando) -> float:
    """Una data dell'elenco (ldap3 la da' gia' letta) in secondi; 0 se non c'e'."""
    if isinstance(quando, (list, tuple)):
        quando = quando[0] if quando else None
    try:
        return quando.timestamp()
    except AttributeError:
        return 0


def gruppo_dall_indirizzo(dn: str) -> str:
    """Il nome di un gruppo dal suo indirizzo (cn=<nome>,ou=groups,...), come fa il TAK Server. "" se non e' un gruppo."""
    dn = str(dn)
    if not dn.lower().startswith("cn=") or not dn.lower().endswith("," + GRUPPI):
        return ""
    return re.sub(r"\\([0-9A-Fa-f]{2})|\\(.)", lambda m: chr(int(m[1], 16)) if m[1] else m[2], dn[3:-len(GRUPPI) - 1])


def nome_del_canale(testo: str) -> str:
    """Il nome come lo accetta Mumble: lettere, cifre, spazi e pochi segni. Gli altri diventano un trattino."""
    return " ".join(re.sub(r"[^\w \-=#\[\]{}()@|.]", "-", testo).split())[:80]


def canali_dei_gruppi(gruppi) -> dict:
    sente, parla = set(), set()
    for g in gruppi:
        if not g.lower().startswith("tak_"):
            continue
        g = g[4:].split(",")[0]
        if g.endswith("_READ"):
            sente.add(nome_del_canale(g[:-5]))
        elif g.endswith("_WRITE"):
            parla.add(nome_del_canale(g[:-6]))
        else:
            sente.add(nome_del_canale(g))
            parla.add(nome_del_canale(g))
    return {c: c in parla for c in sorted(sente) if c}


def nome_pulito(testo: str) -> str:
    """Un nome come lo scrive X Voice: senza spazi e senza segni che Mumble non accetta."""
    return re.sub(r"[^\w\-=\[\]{}()@|.]", "", "_".join(testo.split()))[:60]


class Elenco:
    """Gli utenti attivi del login, come risultano dall'ultima lettura."""

    def __init__(self, voci=()):
        """voci: un dizionario per utente, con gli attributi che da' l'elenco LDAP di Authentik."""
        self.persone, letti = {}, []
        for v in voci:
            v = {str(k).lower(): x for k, x in v.items()}
            utente = primo(v.get("cn"))
            attivo = primo(v.get("ak-active", v.get("goauthentik.io/ldap/active"))).lower()
            # tak_portal_hidden: gli utenti di servizio dello stack, che il portale non mostra tra le persone
            servizio = primo(v.get("tak_portal_hidden")).lower() == "true" or utente.lower().startswith("ak-outpost-")
            if not utente or servizio or utente.lower() == SERVIZIO or attivo != "true":
                continue
            gruppi = v.get("memberof") or []
            if isinstance(gruppi, (str, bytes)):
                gruppi = [gruppi]
            letti.append((utente, nome_pulito(primo(v.get("radio_callsign"))),
                          canali_dei_gruppi(filter(None, (gruppo_dall_indirizzo(primo(g)) for g in gruppi))),
                          secondi(v.get("pwdchangedtime"))))
        utenti = {nome_pulito(u).lower() for u, *_ in letti}
        quanti = {}
        for _, n, *_ in letti:
            quanti[n.lower()] = quanti.get(n.lower(), 0) + 1
        self.per_nome = {}
        for u, n, canali, cambiata in letti:
            # un nominativo di due persone, o uguale al nome utente di un'altra, non dice chi e': resta il nome utente
            if n and (quanti[n.lower()] > 1 or (n.lower() in utenti and n.lower() != nome_pulito(u).lower())):
                n = ""
            p = Persona(u, n or nome_pulito(u), canali, cambiata)
            self.persone[u.lower()] = p
            self.per_nome[p.nominativo.lower()] = p
        for p in self.persone.values():
            self.per_nome[nome_pulito(p.utente).lower()] = p

    def utente(self, nome):
        return self.persone.get(nome.strip().lower())

    def cerca(self, nome):
        """Una persona dal nome utente o dal nominativo."""
        return self.utente(nome) or self.per_nome.get(nome_pulito(nome).lower())

    def canali(self) -> set:
        """Quelli in cui puo' entrare almeno una persona."""
        return {c for p in self.persone.values() for c in p.canali}


def dispositivo(nome: str) -> str:
    """La parte del nome dopo "---": distingue i due collegamenti che X Voice tiene aperti. "" per le altre app."""
    return re.sub(r"[^A-Za-z0-9]", "", nome.partition(SEPARATORE)[2])[:24]


def nome_mostrato(persona, nome: str, elenco) -> str:
    """Il nome con cui compare. Lo decide lo stack, non il telefono: nessuno si presenta con il nome di un altro. X Voice
    conserva il nominativo del telefono, purche' non sia quello di un'altra persona."""
    d = dispositivo(nome)
    if not d:
        return persona.nominativo
    testa = nome_pulito(nome.partition(SEPARATORE)[0])
    if not testa or elenco.cerca(testa) not in (None, persona):
        testa = persona.nominativo
    return testa + SEPARATORE + d


def numero(persona, d: str) -> int:
    """Il numero dell'utente in Mumble. E' sempre lo stesso per la stessa persona sullo stesso dispositivo: chi rientra
    dopo aver perso la rete prende il posto del suo collegamento di prima, invece di trovare il nome occupato."""
    h = hashlib.sha256(f"{persona.utente.lower()}|{d}".encode()).digest()
    return 1000 + int.from_bytes(h[:4], "big") % (2 ** 31 - 2000)


def gruppi_del_canale(canale: str):
    """I due gruppi di Mumble di un canale: chi ci entra e chi ci parla. Il nome vero puo' avere segni che nei permessi
    di Mumble vogliono dire altro."""
    h = hashlib.sha256(canale.encode()).hexdigest()[:16]
    return "sente" + h, "parla" + h


def gruppi_della_persona(persona) -> list:
    fatto = []
    for canale, parla in persona.canali.items():
        sente_g, parla_g = gruppi_del_canale(canale)
        fatto += [sente_g, parla_g] if parla else [sente_g]
    return fatto


def impronta(der: bytes) -> str:
    """Quella con cui il TAK Server segna un certificato revocato (SHA-256), senza due punti e minuscola."""
    return hashlib.sha256(der).hexdigest()


def utente_del_certificato(der: bytes, autorita: bytes, adesso) -> str:
    """Il nome utente scritto in un certificato TAK personale (CN), se lo ha firmato una delle autorita' date e oggi vale.
    "" altrimenti. Che il telefono abbia davvero la chiave lo garantisce il collegamento cifrato."""
    from datetime import timezone
    from cryptography import x509
    from cryptography.x509.oid import ExtensionOID, NameOID

    def vale(c):
        if hasattr(c, "not_valid_before_utc"):          # da cryptography 42; prima le date sono UTC senza dirlo
            return c.not_valid_before_utc <= adesso <= c.not_valid_after_utc
        return c.not_valid_before.replace(tzinfo=timezone.utc) <= adesso <= c.not_valid_after.replace(tzinfo=timezone.utc)
    try:
        cert = x509.load_der_x509_certificate(der)
        if not vale(cert):
            return ""
        try:
            if cert.extensions.get_extension_for_oid(ExtensionOID.BASIC_CONSTRAINTS).value.ca:
                return ""
        except x509.ExtensionNotFound:
            pass
        for ca in x509.load_pem_x509_certificates(autorita):
            try:
                cert.verify_directly_issued_by(ca)
            except Exception:
                continue
            if vale(ca):
                nomi = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
                return str(nomi[0].value).strip() if len(nomi) == 1 else ""
    except Exception:
        pass
    return ""
