"""Gli accessi della voce: a ogni telefono che si presenta a Mumble risponde se entra, con che nome e in quali canali.

Mumble non sa niente del login: a ogni accesso chiede a questo programma ("autenticatore", interfaccia Ice di Mumble), e
con forceExternalAuth=true, se non lo trova, non fa entrare nessuno. Si entra in due modi:
  - con il certificato TAK personale che il telefono ha preso all'arruolamento (X Voice): lo deve aver firmato
    l'autorita' del TAK Server, non deve essere revocato, e la persona deve essere un utente attivo del login;
  - con nome utente (o nominativo) e password del login: la controlla l'elenco (LDAP) di Authentik.
I canali sono quelli del TAK Server assegnati nel portale (regole.py). Ogni pochi secondi si rimettono a posto canali,
permessi e persone collegate: un canale tolto o un utente disattivato valgono anche per chi sta gia' parlando.

Mumble aspetta la risposta di "authenticate" con tutto il resto fermo: li' dentro non si chiama mai Mumble (si bloccherebbe)
e l'unica attesa e' il controllo della password.

  accessi.py            il servizio
  accessi.py stato      stampa l'ultimo stato scritto; esce con 1 se e' vecchio o se qualcosa non va
"""
import collections
import datetime
import hashlib
import hmac
import json
import os
import ssl
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import regole  # noqa: E402

STATO = os.environ.get("ACCESSI_STATO", "/stato")
DAL_TAK = os.environ.get("ACCESSI_DAL_TAK", "/dal-tak")
ELENCO = os.environ.get("ACCESSI_ELENCO", "takit-elenco")
TAK = os.environ.get("ACCESSI_TAK", "")
OGNI_ELENCO, OGNI_REVOCHE, OGNI_GIRO = 20, 60, 3
SBAGLIATE, FINESTRA = 5, 300            # password sbagliate per la stessa persona, e in quanti secondi
RADICE = 0
# I permessi di Mumble (ACL.h). ASCOLTA e' "ascolta il canale senza entrarci" (dalla 1.4)
PASSA, ENTRA, PARLA, SUSSURRA, SCRIVE, ASCOLTA = 0x2, 0x4, 0x8, 0x100, 0x200, 0x800
ALTRI = 0x10 | 0x20 | 0x40 | 0x80 | 0x400 | 0x80000      # zittire, spostare, creare e collegare canali, registrarsi
DEL_CANALE = ENTRA | PARLA | SUSSURRA | SCRIVE | ASCOLTA


def dice(testo):
    print(testo, flush=True)


def scrivi(nome, dati):
    temporaneo = os.path.join(STATO, "." + nome)
    with open(temporaneo, "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False)
    os.replace(temporaneo, os.path.join(STATO, nome))


# --- l'elenco del login -----------------------------------------------------------------------------------------------
class ElencoNonRisponde(Exception):
    pass


def collegamento(dn, password, attesa):
    import ldap3
    return ldap3.Connection(ldap3.Server(ELENCO, port=3389, connect_timeout=1), user=dn, password=password,
                            receive_timeout=attesa, raise_exceptions=False)


def leggi_l_elenco():
    c = collegamento(f"cn={regole.SERVIZIO},{regole.UTENTI}", os.environ["LDAP_SERVIZIO_PASSWORD"], 30)
    try:
        if not c.bind():
            raise ElencoNonRisponde("l'elenco del login rifiuta l'utente di servizio")
        c.search(regole.UTENTI, "(objectClass=user)", attributes=["*"])
        voci = [dict(v["attributes"]) for v in c.response or [] if v.get("type") == "searchResEntry"]
    except ElencoNonRisponde:
        raise
    except Exception as e:
        raise ElencoNonRisponde(f"l'elenco del login non risponde ({type(e).__name__})")
    finally:
        try:
            c.unbind()
        except Exception:
            pass
    if len(voci) < 2:
        raise ElencoNonRisponde("l'elenco del login non mostra gli utenti")
    return regole.Elenco(voci)


def password_giusta(utente, password):
    """True o False; None se in questo momento non si puo' sapere. In tutto meno di cinque secondi: dopo, Mumble toglie
    l'autenticatore."""
    from ldap3.utils.dn import escape_rdn
    try:
        c = collegamento(f"cn={escape_rdn(utente)},{regole.UTENTI}", password, 3)
        try:
            c.bind()
            codice = (c.result or {}).get("result")
        finally:
            c.unbind()
    except Exception:
        return None
    return True if codice == 0 else False if codice == 49 else None


# --- i certificati revocati -------------------------------------------------------------------------------------------
def leggi_le_revoche():
    contesto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # come il portale: si guarda che il TAK Server sia firmato dalla sua autorita', non il nome
    contesto.check_hostname = False
    contesto.load_verify_locations(cafile=os.path.join(DAL_TAK, "ca.pem"))
    contesto.load_cert_chain(os.path.join(DAL_TAK, "servizi.pem"))
    apri = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=contesto))
    with apri.open(f"https://{TAK}:8443/Marti/api/certadmin/cert/revoked", timeout=30) as r:
        voci = json.loads(r.read(100_000_000))["data"]
    return {str(v["hash"]).replace(":", "").lower() for v in voci or []}


# --- lo stato in comune -----------------------------------------------------------------------------------------------
class Accessi:
    def __init__(self):
        self.elenco, self.letto, self.difetto_elenco = None, 0, "l'elenco del login non è ancora stato letto"
        self.revocati, self.difetto_revoche = None, ""
        self.vuoti = 0
        self.sbagliate = collections.defaultdict(collections.deque)
        self.chiave, self.buone = os.urandom(32), collections.defaultdict(dict)
        try:
            with open(os.path.join(STATO, "revocati.json"), encoding="utf-8") as f:
                self.revocati = set(json.load(f))
        except (OSError, ValueError):
            pass

    def aggiorna_l_elenco(self):
        try:
            nuovo = leggi_l_elenco()
        except ElencoNonRisponde as e:
            if self.difetto_elenco != str(e):
                dice(f"! {e}")
            self.difetto_elenco = str(e)
            return
        # Un elenco che di colpo non ha piu' nessun canale puo' essere un avamposto appena ripartito: prima di togliere
        # tutti dai canali lo si rilegge.
        if self.elenco and self.elenco.canali() and not nuovo.canali() and self.vuoti < 3:
            self.vuoti += 1
            return
        self.vuoti = 0
        if self.difetto_elenco:
            dice(f"✔ elenco del login letto: {len(nuovo.persone)} utenti attivi, {len(nuovo.canali())} canali")
        self.elenco, self.letto, self.difetto_elenco = nuovo, time.time(), ""

    def aggiorna_le_revoche(self):
        try:
            nuovi = leggi_le_revoche()
        except Exception as e:
            if not self.difetto_revoche:
                dice(f"! certificati revocati non letti dal TAK Server ({type(e).__name__}: {e})")
            self.difetto_revoche = f"il TAK Server non dà l'elenco dei certificati revocati ({type(e).__name__})"
            return
        if self.difetto_revoche or self.revocati is None:
            dice(f"✔ certificati revocati letti dal TAK Server: {len(nuovi)}")
        if nuovi != self.revocati:
            scrivi("revocati.json", sorted(nuovi))
        self.revocati, self.difetto_revoche = nuovi, ""

    def password(self, persona, password):
        """True, False o None come password_giusta, con due regole in piu':
          - dopo troppi errori non lo chiede piu' ad Authentik per un po'. Una password gia' andata bene passa comunque al
            controllo: chi prova a caso con il nome di un altro non lo chiude fuori;
          - una password andata bene prima dell'ultimo cambio non vale piu'. L'elenco del login la darebbe ancora per buona:
            tiene in memoria i controlli riusciti finche' non riparte (moduli/identita/servizi/elenco/takit-elenco.yaml).
        Di ogni password si tiene solo un segno, in memoria, con una chiave che cambia a ogni avvio."""
        chi, adesso = persona.utente.lower(), time.monotonic()
        segno = hmac.new(self.chiave, password.encode(), hashlib.sha256).digest()
        errori, buone = self.sbagliate[chi], self.buone[chi]
        while errori and adesso - errori[0] > FINESTRA:
            errori.popleft()
        if segno in buone:
            if buone[segno] < persona.cambiata:
                return False
        elif len(errori) >= SBAGLIATE:
            return False
        esito = password_giusta(persona.utente, password)
        if esito:
            buone.setdefault(segno, time.time())
            errori.clear()
        elif esito is False:
            buone.pop(segno, None)
            errori.append(adesso)
        return esito

    def autentica(self, nome, password, certificati):
        """(numero, nome mostrato, gruppi). Numeri negativi: -1 non entra, -3 riprovare tra poco."""
        elenco = self.elenco
        no, dopo = (-1, "", []), (-3, "", [])
        chiesto = nome[:80].replace("\n", " ")
        if elenco is None:
            dice(f"✘ {chiesto}: {self.difetto_elenco}")
            return dopo
        persona = come = None
        if certificati:
            try:
                with open(os.path.join(DAL_TAK, "ca.pem"), "rb") as f:
                    autorita = f.read()
            except OSError:
                autorita = b""
            der = certificati[0]
            utente = regole.utente_del_certificato(der, autorita, datetime.datetime.now(datetime.timezone.utc))
            if utente:
                # un certificato revocato e' un telefono perso: non entra nemmeno con la password salvata li' dentro
                if self.revocati is not None and regole.impronta(der) in self.revocati:
                    dice(f"✘ {chiesto}: certificato TAK di {utente} revocato")
                    return no
                persona = elenco.utente(utente)
                come = "certificato TAK"
                if persona and self.revocati is None:
                    persona = None
                    if not password:
                        dice(f"✘ {chiesto}: certificati revocati non ancora letti dal TAK Server")
                        return dopo
        if persona is None:
            persona, come = elenco.cerca(nome.partition(regole.SEPARATORE)[0]), "password"
            if persona is None or not password:
                dice(f"✘ {chiesto}: " + ("nessuna password e nessun certificato TAK valido" if persona else "non è un utente attivo"))
                return no
            esito = self.password(persona, password)
            if not esito:
                dice(f"✘ {chiesto}: " + ("il login non risponde" if esito is None else "password sbagliata"))
                return dopo if esito is None else no
        mostrato = regole.nome_mostrato(persona, nome, elenco)
        dice(f"✔ {persona.utente} entra come {mostrato} ({come}); canali: {', '.join(persona.canali) or 'nessuno'}")
        return regole.numero(persona, regole.dispositivo(nome)), mostrato, regole.gruppi_della_persona(persona)


# --- Mumble -----------------------------------------------------------------------------------------------------------
class Voce:
    """I giri su Mumble: autenticatore al suo posto, canali e permessi, persone collegate."""

    def __init__(self, accessi, comunicatore):
        import Ice
        self.Ice, self.accessi, self.ic = Ice, accessi, comunicatore
        self.M = self.autenticatore = None
        self.sessioni = {}          # sessione: [utente, gruppi dati, impronta del certificato]
        self.canali = {}            # nome: numero
        self.persone = {}           # per "Controlla la voce"
        self.visti = None

    def meta(self):
        return self.ic.stringToProxy("Meta:" + os.environ["ACCESSI_MUMBLE"])

    def prepara(self):
        """Le definizioni dell'interfaccia le da' Mumble stesso: sono sempre quelle della versione accesa."""
        if self.M is None:
            Ice = self.Ice
            bene, risposta = self.meta().ice_invoke("getSlice", Ice.OperationMode.Idempotent, bytes([6, 0, 0, 0, 1, 1]))
            risposta = bytes(risposta)[6:]
            quanti, da = (risposta[0], 1) if risposta[0] < 255 else (int.from_bytes(risposta[1:5], "little"), 5)
            if not bene or quanti < 1000:
                raise RuntimeError("Mumble non dà le definizioni della sua interfaccia")
            with tempfile.TemporaryDirectory() as cartella:
                percorso = os.path.join(cartella, "MumbleServer.ice")
                with open(percorso, "wb") as f:
                    f.write(risposta[da:da + quanti])
                Ice.loadSlice("", ["-I" + Ice.getSliceDir(), "--all", percorso])
            import MumbleServer
            self.M = MumbleServer
        if self.autenticatore is None:
            accessi, M = self.accessi, self.M

            class Autenticatore(M.ServerAuthenticator):
                def authenticate(self, name, pw, certificates, certhash, certstrong, current=None):
                    try:
                        return accessi.autentica(name, pw, [bytes(c) for c in certificates])
                    except Exception as e:
                        dice(f"✘ {name[:80]}: errore nel controllo ({type(e).__name__}: {e})")
                        return -3, "", []

                def getInfo(self, id, current=None):
                    return False, {}

                def nameToId(self, name, current=None):
                    return -2

                def idToName(self, id, current=None):
                    return ""

                def idToTexture(self, id, current=None):
                    return bytes()

            adattatore = self.ic.createObjectAdapterWithEndpoints("accessi", os.environ["ACCESSI_QUI"])
            self.autenticatore = M.ServerAuthenticatorPrx.uncheckedCast(adattatore.addWithUUID(Autenticatore()))
            adattatore.activate()

    def giro(self):
        self.prepara()
        server = self.M.MetaPrx.uncheckedCast(self.meta()).getBootedServers()
        if not server:
            raise RuntimeError("Mumble non ha ancora acceso il suo server")
        server = server[0]
        # Si ripete a ogni giro: Mumble lo dimentica quando riparte, e lo toglie se una volta non gli risponde.
        server.setAuthenticator(self.autenticatore)
        elenco = self.accessi.elenco
        if elenco is None:
            return
        self.metti_i_canali(server, elenco)
        self.guarda_le_persone(server, elenco)

    def permessi(self, canale):
        ACL = self.M.ACL

        def regola(gruppo, concede, nega):
            return ACL(applyHere=True, applySubs=canale is None, inherited=False, userid=-1, group=gruppo, allow=concede, deny=nega)
        if canale is None:          # la radice: ci si arriva entrando, ma non ci si parla
            return [regola("all", PASSA | ENTRA, PARLA | SUSSURRA | SCRIVE | ASCOLTA | ALTRI)]
        sente, parla = regole.gruppi_del_canale(canale)
        return [regola("all", PASSA, DEL_CANALE | ALTRI), regola(sente, ENTRA | SCRIVE | ASCOLTA, 0), regola(parla, PARLA | SUSSURRA, 0)]

    def metti_i_permessi(self, server, numero, canale):
        def forma(voci):
            return [(a.applyHere, a.applySubs, a.userid, a.group, a.allow, a.deny) for a in voci if not a.inherited]
        voluti = self.permessi(canale)
        ora, gruppi, eredita = server.getACL(numero)
        if forma(ora) != forma(voluti) or [g for g in gruppi if not g.inherited and (g.add or g.remove)] or not eredita:
            server.setACL(numero, voluti, [], True)

    def metti_i_canali(self, server, elenco):
        if self.visti is elenco and self.canali.keys() == elenco.canali():
            presenti = {c.id for c in server.getChannels().values()}
            if presenti == {RADICE, *self.canali.values()}:
                return
        voluti, ora = elenco.canali(), {}
        self.metti_i_permessi(server, RADICE, None)
        for c in sorted(server.getChannels().values(), key=lambda c: c.id):
            if c.id == RADICE:
                continue
            if c.parent == RADICE and c.name in voluti and c.name not in ora:
                ora[c.name] = c.id
            elif c.parent == RADICE:
                dice(f"- canale \"{c.name}\" tolto: non è assegnato a nessuno")
                server.removeChannel(c.id)      # chi e' dentro torna nella radice
        for nome in sorted(voluti - ora.keys()):
            ora[nome] = server.addChannel(nome, RADICE)
            dice(f"+ canale \"{nome}\" creato")
        for nome, numero in ora.items():
            self.metti_i_permessi(server, numero, nome)
        self.canali, self.visti = ora, elenco

    def chi_e(self, utente, elenco):
        """La persona di un collegamento, dal numero che le ha dato l'autenticatore (vale anche se questo programma e'
        ripartito nel frattempo)."""
        d = regole.dispositivo(utente.name)
        return next((p for p in elenco.persone.values() if regole.numero(p, d) == utente.userid), None)

    def guarda_le_persone(self, server, elenco):
        nomi = {v: k for k, v in self.canali.items()}
        presenti, collegati = {}, server.getUsers()
        for sessione, u in collegati.items():
            try:
                persona = self.una_persona(server, elenco, u, nomi)
            except (self.M.InvalidSessionException, self.M.InvalidChannelException):
                continue            # uscita proprio adesso, o canale appena tolto
            if persona:
                presenti.setdefault(nomi.get(u.channel, ""), []).append([u.name, persona.utente])
        self.sessioni = {s: v for s, v in self.sessioni.items() if s in collegati}
        self.persone = presenti

    def una_persona(self, server, elenco, u, nomi):
        s = u.session
        persona = self.chi_e(u, elenco)
        if persona is None:
            dice(f"- {u.name} scollegato: l'account non c'è più o è disattivato")
            server.kickUser(s, "Account non attivo")
            return None
        nota = self.sessioni.get(s)
        nuova = nota is None or nota[0] != persona.utente
        if nuova:
            catena = server.getCertificateList(s)
            nota = self.sessioni[s] = [persona.utente, None, regole.impronta(bytes(catena[0])) if catena else ""]
        if nota[2] and nota[2] in (self.accessi.revocati or ()):
            dice(f"- {u.name} scollegato: certificato TAK di {persona.utente} revocato")
            server.kickUser(s, "Certificato revocato")
            return None
        voluti = set(regole.gruppi_della_persona(persona))
        zitto = None
        if nota[1] != voluti:
            zitto = server.getState(s).suppress
            for canale in self.canali:
                for g in regole.gruppi_del_canale(canale):
                    if g in voluti:
                        server.addUserToGroup(RADICE, s, g)
                    else:
                        server.removeUserFromGroup(RADICE, s, g)
            for numero in server.getListeningChannels(s):
                if nomi.get(numero) not in persona.canali:
                    server.stopListening(s, numero)
            if not nuova:
                dice(f"- {u.name}: canali cambiati: {', '.join(persona.canali) or 'nessuno'}")
            nota[1] = voluti
        # dove sta e se puo' parlare
        stato = server.getState(s)
        dove = nomi.get(stato.channel)
        if stato.channel != RADICE and dove not in persona.canali:
            stato.channel, stato.suppress = RADICE, True
            server.setState(stato)
        elif nuova and stato.channel == RADICE and len(persona.canali) == 1 and not regole.dispositivo(u.name):
            unico = next(iter(persona.canali))           # un canale solo: ci entra da se'
            stato.channel, stato.suppress = self.canali[unico], not persona.canali[unico]
            server.setState(stato)
        elif dove and stato.suppress == persona.canali[dove]:
            stato.suppress = not persona.canali[dove]
            server.setState(stato)
        elif dove and zitto and not stato.suppress:
            # Mumble 1.5.939 a chi puo' di nuovo parlare manda l'avviso sbagliato ("non puoi parlare": clearACLCache, in
            # Server.cpp), e l'app non trasmette. Spento e riacceso da qui, l'avviso arriva giusto.
            stato.suppress = True
            server.setState(stato)
            stato.suppress = False
            server.setState(stato)
        u.channel = stato.channel
        return persona


def ripeti(che_cosa, ogni):
    def gira():
        while True:
            try:
                che_cosa()
            except Exception as e:
                dice(f"! {type(e).__name__}: {e}")
            time.sleep(ogni)
    threading.Thread(target=gira, daemon=True).start()


def servizio():
    import Ice
    dati = Ice.InitializationData()
    dati.properties = Ice.createProperties()
    for k, v in {"Ice.ImplicitContext": "Shared", "Ice.Default.EncodingVersion": "1.0", "Ice.MessageSizeMax": "65536",
                 "Ice.ThreadPool.Server.Size": "2", "Ice.Override.ConnectTimeout": "3000",
                 "Ice.Default.InvocationTimeout": "15000", "Ice.Warn.Connections": "0"}.items():
        dati.properties.setProperty(k, v)
    ic = Ice.initialize(dati)
    ic.getImplicitContext().put("secret", os.environ["VOCE_COMANDI_PASSWORD"])
    accessi = Accessi()
    voce = Voce(accessi, ic)
    ripeti(accessi.aggiorna_l_elenco, OGNI_ELENCO)
    ripeti(accessi.aggiorna_le_revoche, OGNI_REVOCHE)
    prima = None
    while True:
        try:
            voce.giro()
            difetto = ""
        except Exception as e:
            difetto = f"Mumble non risponde ai comandi ({type(e).__name__})"
            if prima != difetto:
                dice(f"! {difetto}: {' '.join(str(e).split())[:300]}")
        if prima and not difetto:
            dice("✔ Mumble risponde di nuovo ai comandi")
        elif prima is None and not difetto:
            dice("✔ collegato a Mumble")
        prima = difetto
        scrivi("stato.json", {
            "quando": time.time(), "mumble": difetto, "elenco": accessi.difetto_elenco, "letto": accessi.letto,
            "revoche": accessi.difetto_revoche, "revoche_lette": accessi.revocati is not None,
            "utenti": len(accessi.elenco.persone) if accessi.elenco else 0,
            "canali": sorted(voce.canali), "persone": voce.persone if not difetto else {}})
        time.sleep(OGNI_GIRO)


def stato():
    """Righe per gli script: prima i difetti ("ERRORE ..." ferma la voce, "ATTENZIONE ..." no), poi i canali."""
    try:
        with open(os.path.join(STATO, "stato.json"), encoding="utf-8") as f:
            s = json.load(f)
    except (OSError, ValueError):
        s = {"quando": 0}
    if time.time() - s["quando"] > 60:
        print("ERRORE il controllo degli accessi è fermo")
        return 1
    difetti = [x for x in (s["mumble"], s["elenco"] if not s["letto"] else "") if x]
    for d in difetti:
        print("ERRORE " + d)
    if s["letto"] and s["elenco"] and time.time() - s["letto"] > 180:
        print("ATTENZIONE " + s["elenco"] + ": si entra solo con il certificato TAK")
    if s["revoche"]:
        print("ATTENZIONE " + s["revoche"] + ("" if s["revoche_lette"] else ": con il certificato TAK non si entra"))
    print(f"UTENTI {s['utenti']}")
    for canale in ["", *s["canali"]]:
        dentro = ", ".join(n if n.lower() == u.lower() else f"{n} ({u})" for n, u in sorted(s["persone"].get(canale, [])))
        print("CANALE " + (canale or "(ingresso, qui non si parla)") + ": " + (dentro or "nessuno"))
    return 1 if difetti else 0


if __name__ == "__main__":
    sys.exit(stato() if sys.argv[1:] == ["stato"] else servizio())
