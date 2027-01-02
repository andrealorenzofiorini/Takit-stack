"""Il modulo Assistente (connettore per Claude): la scheda, il server MCP con l'autorizzazione OAuth per Claude davanti
a un login finto, gli strumenti di lettura, le richieste di pulsanti ricontrollate dalla console, il collegamento al
login unico con un Authentik finto e l'installazione con systemd finto."""
import base64
import grp
import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
MODULO = os.path.join(RADICE, "moduli", "assistente")
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, os.path.join(MODULO, "servizi"))
sys.path.insert(0, QUI)

import assistente as a_  # noqa: E402
import controlla  # noqa: E402
import finto  # noqa: E402
import finto_authentik  # noqa: E402
import impianto as lib  # noqa: E402
import takit_console as c_  # noqa: E402

RITORNO_CLAUDE = "https://claude.ai/api/mcp/auth_callback"


def scrivi(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


def carica(percorso):
    with open(percorso, encoding="utf-8") as f:
        return json.load(f)


def scheda():
    with open(os.path.join(MODULO, "modulo.json"), encoding="utf-8") as f:
        return json.load(f)


def pkce():
    verificatore = base64.urlsafe_b64encode(os.urandom(40)).rstrip(b"=").decode()
    sfida = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode()).digest()).rstrip(b"=").decode()
    return verificatore, sfida


class LoginFinto(http.server.ThreadingHTTPServer):
    """Il login unico visto dal connettore: scambio del codice, rinnovo, chi e' l'utente."""
    daemon_threads = True

    def __init__(self):
        self.utente = {"preferred_username": "amministratore-prova", "groups": ["authentik Admins", "tak_VA"]}
        self.codici = {}          # codice -> sfida PKCE
        self.rinnovi = set()
        self.rinnovo_rifiutato = False
        self.utente_guasto = 0    # quante volte ancora "chi e'" risponde con un guasto
        self.chiamate = []
        super().__init__(("127.0.0.1", 0), GestoreLogin)
        self.porta = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def chiudi(self):
        self.shutdown()
        self.server_close()

    def dati(self):
        b = f"http://127.0.0.1:{self.porta}"
        return {"autorizza": b + "/authorize/", "gettone": b + "/token/", "utente": b + "/userinfo/",
                "client_id": "id-del-connettore", "client_secret": "segreto-del-connettore"}


class GestoreLogin(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, codice, dati):
        corpo = json.dumps(dati).encode()
        self.send_response(codice)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}
        L = self.server
        L.chiamate.append(q.get("grant_type"))
        if q.get("client_id") != "id-del-connettore" or q.get("client_secret") != "segreto-del-connettore":
            return self._json(401, {"error": "invalid_client"})
        if q.get("grant_type") == "authorization_code":
            sfida = L.codici.pop(q.get("code"), None)
            calcolata = base64.urlsafe_b64encode(hashlib.sha256(q.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
            if sfida is None or sfida != calcolata:
                return self._json(400, {"error": "invalid_grant"})
        elif q.get("grant_type") == "refresh_token":
            if L.rinnovo_rifiutato or q.get("refresh_token") not in L.rinnovi:
                return self._json(400, {"error": "invalid_grant"})
            L.rinnovi.discard(q["refresh_token"])
        else:
            return self._json(400, {"error": "unsupported_grant_type"})
        rinnovo = "ak-rinnovo-" + os.urandom(6).hex()
        L.rinnovi.add(rinnovo)
        return self._json(200, {"access_token": "ak-accesso", "refresh_token": rinnovo, "token_type": "Bearer"})

    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer ak-accesso":
            return self._json(401, {"error": "invalid_token"})
        if self.server.utente_guasto:
            self.server.utente_guasto -= 1
            return self._json(503, {"error": "guasto"})
        return self._json(200, self.server.utente)


class Banco(unittest.TestCase):
    """Il connettore acceso davanti a un login finto, con una cartella di lavoro della console finta."""

    def setUp(self):
        self.base_dir = finto.cartella_temporanea(self)
        self.lavoro = os.path.join(self.base_dir, "lavoro")
        self.stato_dir = os.path.join(self.base_dir, "stato")
        for d in (("pubblico", "esiti"), ("assistente", "richieste"), ("assistente", "consegne")):
            os.makedirs(os.path.join(self.lavoro, *d), exist_ok=True)
        os.makedirs(self.stato_dir)
        self.login = LoginFinto()
        self.addCleanup(self.login.chiudi)
        scrivi(os.path.join(self.lavoro, "assistente", "login.json"), json.dumps(self.login.dati()))
        self.scrivi_stato()
        self.base = "https://mcp.lab.esempio.org"
        self.servizio = a_.crea_servizio(self.lavoro, self.stato_dir, RADICE, self.base)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), a_.gestore_per(self.servizio))
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close()))
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def scrivi_stato(self, moduli=None):
        moduli = moduli if moduli is not None else [
            {"id": "sistema", "nome": "Sistema", "in_uso": True, "salute": {"tipo": "ok", "testo": "risponde"},
             "azioni": [{"id": "rapporto", "nome": "Prepara un rapporto per l'assistenza", "descrizione": "...",
                         "consegna": {"nome": "takit-rapporto.txt"}},
                        {"id": "riavvia-server", "nome": "Riavvia il server", "descrizione": "..."}]},
            {"id": "hub-icaro", "nome": "Hub di ICARO", "in_uso": False, "azioni": [{"id": "controlla"}],
             "versione": {"installata": "0.3.6", "ultima": "0.3.7", "nuova": True,
                          "novita": {"voci": [{"versione": "0.3.7", "punti": ["testo scritto da un altro progetto"]}]}}}]
        lib.scrivi_json(os.path.join(self.lavoro, "pubblico", "stato.json"),
                        {"console": "2.8.0", "generato": int(time.time()), "dominio": "lab.esempio.org",
                         "stack": {"versione": "2.8.0", "nuove": 0}, "moduli": moduli,
                         "controlli": [{"id": "codice", "titolo": "Codice dal telefono per gli amministratori"}]})

    def scrivi_esito(self, lid, **campi):
        e = dict({"id": lid, "tipo": "azione", "modulo": "sistema", "azione": "rapporto", "nome": "Sistema: rapporto",
                  "utente": "claude.amministratore-prova", "inizio": int(time.time()), "fine": int(time.time()), "codice": 0,
                  "uscita": "== In breve\n✔ fatto"}, **campi)
        lib.scrivi_json(os.path.join(self.lavoro, "pubblico", "esiti", f"{int(time.time() * 1000):015d}-{lid}.json"), e)

    # --- HTTP -------------------------------------------------------------------------------------------------------
    def chiedi(self, metodo, percorso, corpo=None, tipo="application/json", intestazioni=None):
        dati = None
        if corpo is not None:
            dati = json.dumps(corpo).encode() if tipo == "application/json" else urllib.parse.urlencode(corpo).encode()
        rq = urllib.request.Request(self.url + percorso, data=dati, method=metodo,
                                    headers=dict({"Content-Type": tipo} if dati else {}, **(intestazioni or {})))

        class SenzaRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        apri = urllib.request.build_opener(SenzaRedirect, urllib.request.ProxyHandler({}))
        try:
            with apri.open(rq, timeout=20) as r:
                return r.status, dict(r.headers), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode()

    def registra(self, ritorni=(RITORNO_CLAUDE,)):
        codice, _, corpo = self.chiedi("POST", "/register", {"redirect_uris": list(ritorni), "client_name": "Claude",
                                                             "token_endpoint_auth_method": "none"})
        self.assertEqual(codice, 201, corpo)
        return json.loads(corpo)["client_id"]

    def collega(self, ritorno=RITORNO_CLAUDE, consenti=True):
        """Tutto il giro di Claude: registrazione, autorizzazione, login, conferma, codice, gettoni."""
        cid = self.registra((ritorno,))
        verificatore, sfida = pkce()
        q = {"response_type": "code", "client_id": cid, "redirect_uri": ritorno, "code_challenge": sfida,
             "code_challenge_method": "S256", "state": "stato-di-claude", "scope": "takit",
             "resource": self.base + "/mcp"}
        codice, h, _ = self.chiedi("GET", "/authorize?" + urllib.parse.urlencode(q))
        self.assertEqual(codice, 302)
        verso = urllib.parse.urlsplit(h["Location"])
        al_login = dict(urllib.parse.parse_qsl(verso.query))
        self.assertTrue(h["Location"].startswith(self.login.dati()["autorizza"]))
        self.assertEqual(al_login["redirect_uri"], self.base + "/callback")
        self.assertEqual(al_login["code_challenge_method"], "S256")
        # il login fa entrare la persona e torna al connettore con un suo codice
        self.login.codici["codice-ak"] = al_login["code_challenge"]
        codice, _, pagina = self.chiedi("GET", "/callback?" + urllib.parse.urlencode(
            {"code": "codice-ak", "state": al_login["state"]}))
        if codice != 200:
            return codice, pagina, None
        gettone = pagina.split('name="gettone" value="')[1].split('"')[0]
        codice, h, _ = self.chiedi("POST", "/consenso", {"gettone": gettone, "scelta": "si" if consenti else "no"},
                                   tipo="application/x-www-form-urlencoded", intestazioni={"Origin": self.base})
        self.assertEqual(codice, 302)
        tornato = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(h["Location"]).query))
        self.assertEqual(tornato["state"], "stato-di-claude")
        if not consenti:
            return 302, tornato, None
        self.assertEqual(tornato["iss"], self.base)
        codice, _, corpo = self.chiedi("POST", "/token", {"grant_type": "authorization_code", "code": tornato["code"],
                                                          "redirect_uri": ritorno, "client_id": cid,
                                                          "code_verifier": verificatore},
                                       tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 200, corpo)
        return 200, json.loads(corpo), cid

    def mcp(self, gettone, metodo, params=None, mid=1):
        return self.chiedi("POST", "/mcp", {"jsonrpc": "2.0", "id": mid, "method": metodo, "params": params or {}},
                           intestazioni={"Authorization": f"Bearer {gettone}"})

    def strumento(self, gettone, nome, argomenti=None):
        codice, _, corpo = self.mcp(gettone, "tools/call", {"name": nome, "arguments": argomenti or {}})
        self.assertEqual(codice, 200, corpo)
        r = json.loads(corpo)["result"]
        return r["content"][0]["text"], r["isError"]


class Scheda(unittest.TestCase):
    def test_modulo_aggiuntivo_del_server_centrale(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        with open(os.path.join(RADICE, "profili", "centrale.json"), encoding="utf-8") as f:
            profilo = json.load(f)
        self.assertIn("assistente", profilo["aggiuntivi"])
        m = scheda()
        self.assertEqual(m["servizi"]["sistema"], ["takit-assistente.service", "takit-assistente-richieste.path"])
        self.assertEqual(m["indirizzi"], [{"tipo": "sottodominio", "valore": "mcp", "accesso": "pubblico",
                                           "porta_locale": 19580}])

    def test_i_pulsanti_dell_elenco_esistono_e_sono_solo_di_lettura(self):
        s = controlla.carica(RADICE)
        elenco = c_.pulsanti_dell_assistente()
        self.assertIn(("sistema", "rapporto"), elenco)
        self.assertGreaterEqual(len(elenco), 10)
        for mid, aid in elenco:
            m = s.moduli[mid]
            a = next(x for x in controlla.azioni_di(m) if x["id"] == aid)
            self.assertEqual(c_.difetto_per_l_assistente(m, a, mid, aid), "", (mid, aid))
            self.assertRegex(a["descrizione"], r"(Non modifica nulla|Non cambia nulla|non modifica nulla|Non installa nulla)",
                             (mid, aid))

    def test_pulsanti_che_modificano_non_si_possono_chiedere(self):
        s = controlla.carica(RADICE)
        for mid, aid in (("sistema", "riavvia-server"), ("sistema", "aggiorna-stack"), ("copie", "ripristina"),
                         ("assistente", "scollega")):
            m = s.moduli[mid]
            a = next((x for x in controlla.azioni_di(m) if x["id"] == aid), {"id": aid})
            self.assertNotEqual(c_.difetto_per_l_assistente(m, a, mid, aid), "", (mid, aid))

    def test_un_pulsante_con_conferma_o_campi_non_si_esegue_anche_se_finisse_nell_elenco(self):
        m = {"formato": 19}
        self.assertIn("conferma", c_.difetto_per_l_assistente(m, {"id": "rapporto", "conferma": "Sicuri?"},
                                                              "sistema", "rapporto"))


class Autorizzazione(Banco):
    def test_metadati_per_claude(self):
        codice, _, corpo = self.chiedi("GET", "/.well-known/oauth-protected-resource")
        d = json.loads(corpo)
        self.assertEqual((codice, d["resource"], d["authorization_servers"]), (200, self.base + "/mcp", [self.base]))
        codice, _, corpo = self.chiedi("GET", "/.well-known/oauth-authorization-server")
        d = json.loads(corpo)
        self.assertEqual(d["code_challenge_methods_supported"], ["S256"])
        self.assertEqual(d["registration_endpoint"], self.base + "/register")
        self.assertEqual(d["token_endpoint_auth_methods_supported"], ["none"])

    def test_senza_gettone_401_con_il_puntatore_ai_metadati(self):
        codice, h, _ = self.chiedi("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(codice, 401)
        self.assertIn(f'resource_metadata="{self.base}/.well-known/oauth-protected-resource"', h["WWW-Authenticate"])
        codice, h, _ = self.mcp("inventato", "tools/list")
        self.assertEqual(codice, 401)
        self.assertIn('error="invalid_token"', h["WWW-Authenticate"])

    def test_registrazione_solo_per_claude(self):
        codice, _, _ = self.chiedi("POST", "/register", {"redirect_uris": ["https://altro.esempio.org/cb"]})
        self.assertEqual(codice, 400)
        codice, _, _ = self.chiedi("POST", "/register", {"redirect_uris": ["http://localhost:4567/callback"]})
        self.assertEqual(codice, 201)
        codice, _, _ = self.chiedi("POST", "/register", {"redirect_uris": ["http://localhost.evil.org/callback"]})
        self.assertEqual(codice, 400)

    def test_collegamento_completo_e_strumenti(self):
        codice, gettoni, _ = self.collega()
        self.assertEqual(codice, 200)
        self.assertEqual(gettoni["token_type"], "Bearer")
        codice, _, corpo = self.mcp(gettoni["access_token"], "initialize",
                                    {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "prova"}})
        r = json.loads(corpo)["result"]
        self.assertEqual(r["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["capabilities"])
        codice, _, corpo = self.chiedi("POST", "/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                       intestazioni={"Authorization": "Bearer " + gettoni["access_token"]})
        self.assertEqual(codice, 202)
        codice, _, corpo = self.mcp(gettoni["access_token"], "tools/list")
        nomi = [t["name"] for t in json.loads(corpo)["result"]["tools"]]
        self.assertEqual(nomi, ["stato_del_server", "sorveglianza", "ultime_operazioni", "risultato_operazione",
                                "pulsanti_disponibili", "esegui_pulsante"])
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in json.loads(corpo)["result"]["tools"]))
        testo, errore = self.strumento(gettoni["access_token"], "stato_del_server")
        d = json.loads(testo)
        self.assertFalse(errore)
        self.assertEqual(d["stack"]["versione"], "2.8.0")
        self.assertIn("memoria", d["misure_di_ora"])
        self.assertEqual(d["moduli"][0]["id"], "sistema")
        # la versione nuova di un modulo si', le sue novita' no: sono testo scritto da altri progetti (stack 2.12.0)
        self.assertEqual(d["moduli"][1]["versione"], {"installata": "0.3.6", "ultima": "0.3.7", "nuova": True})
        self.assertNotIn("testo scritto da un altro progetto", testo)
        # il registro dice chi ha chiesto che cosa
        with open(os.path.join(self.stato_dir, "registro.jsonl"), encoding="utf-8") as f:
            righe = [json.loads(r) for r in f]
        self.assertIn({"evento": "strumento", "utente": "amministratore-prova", "strumento": "stato_del_server"},
                      [{k: v for k, v in r.items() if k in ("evento", "utente", "strumento")} for r in righe])
        # nell'archivio ci sono solo impronte, mai i gettoni
        with open(os.path.join(self.stato_dir, "archivio.json"), encoding="utf-8") as f:
            archivio = f.read()
        self.assertNotIn(gettoni["access_token"], archivio)
        self.assertNotIn(gettoni["refresh_token"], archivio)
        self.assertEqual(os.stat(os.path.join(self.stato_dir, "archivio.json")).st_mode & 0o777, 0o600)

    def test_chi_non_e_amministratore_non_entra(self):
        self.login.utente = {"preferred_username": "volontario", "groups": ["tak_VA"]}
        codice, pagina, _ = self.collega()
        self.assertEqual(codice, 403)
        self.assertIn("amministratori", pagina)

    def test_annullare_la_conferma_torna_a_claude_con_un_rifiuto(self):
        codice, tornato, _ = self.collega(consenti=False)
        self.assertEqual(tornato.get("error"), "access_denied")
        self.assertNotIn("code", tornato)

    def test_la_conferma_viene_solo_dalla_sua_pagina(self):
        codice, _, _ = self.chiedi("POST", "/consenso", {"gettone": "x", "scelta": "si"},
                                   tipo="application/x-www-form-urlencoded",
                                   intestazioni={"Origin": "https://altro.esempio.org"})
        self.assertEqual(codice, 403)

    def test_la_pagina_di_conferma_lascia_al_browser_l_origine(self):
        # (2.8.1) con "no-referrer" Safari mandava "Origin: null" e la conferma era respinta
        codice, h, _ = self.chiedi("GET", "/")
        self.assertEqual(h["Referrer-Policy"], "same-origin")
        codice, _, _ = self.chiedi("POST", "/consenso", {"gettone": "scaduto", "scelta": "si"},
                                   tipo="application/x-www-form-urlencoded", intestazioni={"Origin": "null"})
        self.assertEqual(codice, 400)       # arriva al controllo del gettone, non e' respinta per l'origine

    def test_codice_con_verificatore_sbagliato_o_usato_due_volte(self):
        cid = self.registra()
        verificatore, sfida = pkce()
        with self.servizio.blocco:
            self.servizio.codici[a_.impronta("codice-x")] = {"cliente": cid, "ritorno": RITORNO_CLAUDE, "sfida": sfida,
                                                              "utente": "amministratore-prova", "login": "r",
                                                              "scade": time.time() + 60}
        campi = {"grant_type": "authorization_code", "code": "codice-x", "redirect_uri": RITORNO_CLAUDE,
                 "client_id": cid, "code_verifier": "x" * 50}
        codice, _, corpo = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual((codice, json.loads(corpo)["error"]), (400, "invalid_grant"))
        campi["code_verifier"] = verificatore     # il codice e' gia' stato consumato dal tentativo sbagliato
        codice, _, _ = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 400)

    def test_rinnovo_ruota_e_un_rinnovo_riusato_chiude_il_collegamento(self):
        _, gettoni, cid = self.collega()
        campi = {"grant_type": "refresh_token", "refresh_token": gettoni["refresh_token"], "client_id": cid}
        codice, _, corpo = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 200, corpo)
        nuovi = json.loads(corpo)
        self.assertNotEqual(nuovi["refresh_token"], gettoni["refresh_token"])
        self.assertIn("refresh_token", self.login.chiamate)
        # qualcuno riusa il rinnovo vecchio: tutto il collegamento si chiude, anche il rinnovo nuovo
        codice, _, corpo = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual((codice, json.loads(corpo)["error"]), (400, "invalid_grant"))
        campi["refresh_token"] = nuovi["refresh_token"]
        codice, _, _ = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 400)

    def test_rinnovo_negato_a_chi_non_e_piu_amministratore(self):
        _, gettoni, cid = self.collega()
        self.login.utente = {"preferred_username": "amministratore-prova", "groups": ["tak_VA"]}
        codice, _, corpo = self.chiedi("POST", "/token", {"grant_type": "refresh_token", "client_id": cid,
                                                          "refresh_token": gettoni["refresh_token"]},
                                       tipo="application/x-www-form-urlencoded")
        self.assertEqual((codice, json.loads(corpo)["error"]), (400, "invalid_grant"))

    def test_rinnovo_negato_dal_login(self):
        _, gettoni, cid = self.collega()
        self.login.rinnovo_rifiutato = True
        codice, _, _ = self.chiedi("POST", "/token", {"grant_type": "refresh_token", "client_id": cid,
                                                      "refresh_token": gettoni["refresh_token"]},
                                   tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 400)

    def test_il_login_cade_a_meta_di_un_rinnovo_e_il_collegamento_resta(self):
        _, gettoni, cid = self.collega()
        campi = {"grant_type": "refresh_token", "refresh_token": gettoni["refresh_token"], "client_id": cid}
        self.login.utente_guasto = 1              # da' il rinnovo nuovo, poi non risponde
        codice, _, _ = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 503)
        codice, _, corpo = self.chiedi("POST", "/token", campi, tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 200, corpo)

    def test_le_registrazioni_di_estranei_non_scollegano_claude(self):
        _, gettoni, cid = self.collega()
        archivio = self.servizio.archivio
        for i in range(a_.CLIENTI_MASSIMI + 20):
            archivio.registrazioni.clear()        # come se passassero le ore
            self.assertIsNotNone(archivio.registra([RITORNO_CLAUDE], "estraneo", f"203.0.113.{i % 250}"))
        self.assertIn(cid, archivio.clienti)
        self.assertEqual(len(archivio.clienti), a_.CLIENTI_MASSIMI + 1)
        codice, _, corpo = self.chiedi("POST", "/token", {"grant_type": "refresh_token", "client_id": cid,
                                                          "refresh_token": gettoni["refresh_token"]},
                                       tipo="application/x-www-form-urlencoded")
        self.assertEqual(codice, 200, corpo)

    def test_limite_delle_registrazioni_per_indirizzo(self):
        def registra(da):
            return self.chiedi("POST", "/register", {"redirect_uris": [RITORNO_CLAUDE]}, intestazioni={"X-Forwarded-For": da})[0]
        for i in range(a_.REGISTRAZIONI_PER_INDIRIZZO):
            # il primo indirizzo lo scrive chi chiama: conta l'ultimo, messo dall'ingresso
            self.assertEqual(registra(f"10.9.8.{i}, 203.0.113.7"), 201)
        self.assertEqual(registra("10.9.9.9, 203.0.113.7"), 429)
        self.assertEqual(registra("198.51.100.9"), 201)

    def test_claude_code_con_porta_locale_diversa(self):
        codice, gettoni, _ = self.collega(ritorno="http://localhost:33445/callback")
        self.assertEqual(codice, 200)
        self.assertTrue(a_.stesso_ritorno("http://localhost:1111/callback", "http://localhost:2222/callback"))
        self.assertFalse(a_.stesso_ritorno("http://localhost:1111/callback", "http://127.0.0.1:1111/callback"))

    def test_origine_di_un_browser_estraneo_rifiutata(self):
        _, gettoni, _ = self.collega()
        codice, _, _ = self.chiedi("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                                   intestazioni={"Authorization": "Bearer " + gettoni["access_token"],
                                                 "Origin": "https://altro.esempio.org"})
        self.assertEqual(codice, 403)

    def test_gettoni_restano_dopo_un_riavvio(self):
        _, gettoni, _ = self.collega()
        di_nuovo = a_.crea_servizio(self.lavoro, self.stato_dir, RADICE, self.base)
        self.assertIsNotNone(di_nuovo.archivio.accesso(gettoni["access_token"]))


class Strumenti(Banco):
    def setUp(self):
        super().setUp()
        _, gettoni, _ = self.collega()
        self.g = gettoni["access_token"]

    def test_ultime_operazioni_e_risultato(self):
        self.scrivi_esito("0123456789abcdef", uscita="riga\n" * 10000)
        testo, _ = self.strumento(self.g, "ultime_operazioni", {"quante": 5})
        d = json.loads(testo)
        self.assertEqual(d["operazioni"][0]["id"], "0123456789abcdef")
        self.assertNotIn("uscita", d["operazioni"][0])
        testo, errore = self.strumento(self.g, "risultato_operazione", {"id": "0123456789abcdef"})
        self.assertFalse(errore)
        self.assertIn("da=30000", testo)
        testo, errore = self.strumento(self.g, "risultato_operazione", {"id": "../../etc/passwd"})
        self.assertTrue(errore)

    def test_pulsanti_disponibili_solo_dell_elenco_e_dei_moduli_installati(self):
        testo, _ = self.strumento(self.g, "pulsanti_disponibili")
        self.assertEqual([(v["modulo"], v["azione"]) for v in json.loads(testo)], [("sistema", "rapporto")])

    def test_esegui_pulsante_lascia_la_richiesta_e_restituisce_il_risultato(self):
        cartella = os.path.join(self.lavoro, "assistente", "richieste")
        risposta = {}

        def chiedi():
            risposta["r"] = self.strumento(self.g, "esegui_pulsante", {"modulo": "sistema", "azione": "rapporto"})
        t = threading.Thread(target=chiedi)
        t.start()
        for _ in range(50):
            nomi = [n for n in os.listdir(cartella) if not n.startswith(".")]
            if nomi:
                break
            time.sleep(0.1)
        self.assertEqual(len(nomi), 1)
        with open(os.path.join(cartella, nomi[0]), encoding="utf-8") as f:
            r = json.load(f)
        self.assertEqual((r["utente"], r["modulo"], r["azione"]), ("amministratore-prova", "sistema", "rapporto"))
        # la console esegue e consegna il file
        os.unlink(os.path.join(cartella, nomi[0]))
        scrivi(os.path.join(self.lavoro, "assistente", "consegne", r["id"] + ".txt"), "== Rapporto\nregistri...")
        self.scrivi_esito(r["id"], consegna_assistente=True, assistente=True)
        t.join(20)
        testo, errore = risposta["r"]
        self.assertFalse(errore)
        self.assertIn("parte='file'", testo)
        testo, _ = self.strumento(self.g, "risultato_operazione", {"id": r["id"], "parte": "file"})
        self.assertIn("registri", testo)

    def test_esegui_pulsante_fuori_elenco_rifiutato_senza_richiesta(self):
        testo, errore = self.strumento(self.g, "esegui_pulsante", {"modulo": "sistema", "azione": "riavvia-server"})
        self.assertTrue(errore)
        self.assertEqual(os.listdir(os.path.join(self.lavoro, "assistente", "richieste")), [])

    def test_sorveglianza(self):
        lib.scrivi_json(os.path.join(self.lavoro, "salute.json"),
                        {"quando": int(time.time()), "moduli": {"nucleo-tak": {"tipo": "ok"}}, "server": [{"id": "disco"}]})
        testo, _ = self.strumento(self.g, "sorveglianza")
        self.assertEqual(json.loads(testo)["controlli_del_server"], [{"id": "disco"}])


class RichiesteNellaConsole(unittest.TestCase):
    """Il comando "assistente" della console: ricontrolla le richieste e le mette in coda come pulsanti."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati")}
        scrivi(self.file, json.dumps(d))
        scrivi(d["segreti"], "")
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "sistema", "assistente")})
        self.imp = lib.leggi_impianto(self.file)
        self.richieste = self.imp.p("assistente", "richieste")
        os.makedirs(self.richieste)
        os.makedirs(self.imp.p("assistente", "consegne"))
        os.environ["TAKIT_PROVA_CHIEDI"] = "1"
        self.addCleanup(lambda: os.environ.pop("TAKIT_PROVA_CHIEDI", None))

    def richiesta(self, lid="0123456789abcdef", **campi):
        r = dict({"id": lid, "utente": "amministratore-prova", "modulo": "sistema", "azione": "rapporto"}, **campi)
        scrivi(os.path.join(self.richieste, f"{int(time.time() * 1000):015d}-{lid}.json"), json.dumps(r))

    def in_coda(self):
        cartella = self.imp.p(*c_.LAVORI)
        return [carica(os.path.join(cartella, n)) for n in sorted(os.listdir(cartella))] if os.path.isdir(cartella) else []

    def esiti(self):
        return [e for e in c_.elenco_esiti(self.imp)]

    def test_richiesta_valida_va_in_coda_con_il_nome_di_claude(self):
        self.richiesta()
        self.assertEqual(c_.cmd_assistente(self.imp), 0)
        coda = self.in_coda()
        self.assertEqual(coda, [{"tipo": "azione", "id": "0123456789abcdef", "utente": "claude.amministratore-prova",
                                 "modulo": "sistema", "azione": "rapporto", "assistente": True}])
        self.assertTrue(c_.lavoro_valido(coda[0]))
        self.assertEqual(os.listdir(self.richieste), [])

    def test_pulsante_fuori_elenco_lascia_un_errore_e_non_va_in_coda(self):
        self.richiesta(azione="riavvia-server")
        c_.cmd_assistente(self.imp)
        self.assertEqual(self.in_coda(), [])
        self.assertEqual(self.esiti()[0]["codice"], 2)

    def test_modulo_non_installato(self):
        self.richiesta(modulo="hub-icaro", azione="controlla")
        c_.cmd_assistente(self.imp)
        self.assertEqual(self.in_coda(), [])
        self.assertEqual(self.esiti()[0]["codice"], 2)

    def test_richieste_fatte_male_si_scartano(self):
        self.richiesta(lid="0123456789abcdef", campi="{}")
        scrivi(os.path.join(self.richieste, "000000000000001-aaaaaaaaaaaaaaaa.json"), "non json")
        os.symlink("/etc/passwd", os.path.join(self.richieste, "000000000000002-bbbbbbbbbbbbbbbb.json"))
        scrivi(os.path.join(self.richieste, "altro.txt"), "x")
        c_.cmd_assistente(self.imp)
        self.assertEqual(self.in_coda(), [])
        self.assertEqual(os.listdir(self.richieste), [])

    def test_al_massimo_trenta_all_ora(self):
        lib.scrivi_json(self.imp.p(*c_.ASSISTENTE_CONTO), {"chieste": [time.time()] * 30})
        self.richiesta()
        c_.cmd_assistente(self.imp)
        self.assertEqual(self.in_coda(), [])
        self.assertIn("ultima ora", carica(os.path.join(self.imp.p(*c_.ESITI), os.listdir(self.imp.p(*c_.ESITI))[0]))["uscita"])

    def test_consegna_del_file_al_connettore(self):
        gruppo = grp.getgrgid(os.getegid()).gr_name
        vecchio = c_.GRUPPO_DELL_ASSISTENTE
        c_.GRUPPO_DELL_ASSISTENTE = gruppo
        self.addCleanup(lambda: setattr(c_, "GRUPPO_DELL_ASSISTENTE", vecchio))
        preparato = os.path.join(self.imp.lavoro, "dato")
        scrivi(preparato, "rapporto")
        self.assertEqual(c_.consegna_all_assistente(self.imp, preparato, "0123456789abcdef"), "")
        arrivo = self.imp.p("assistente", "consegne", "0123456789abcdef.txt")
        self.assertEqual(os.stat(arrivo).st_mode & 0o777, 0o640)
        os.symlink("/etc/passwd", preparato + "2")
        self.assertNotEqual(c_.consegna_all_assistente(self.imp, preparato + "2", "1123456789abcdef"), "")


class Installazione(unittest.TestCase):
    """login.py con un Authentik finto, installa.sh e togli.sh con systemd finto (solo i file)."""

    def setUp(self):
        self.ak = finto_authentik.Authentik()
        self.addCleanup(self.ak.chiudi)
        base = finto.cartella_temporanea(self)
        self.file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati")}
        scrivi(self.file, json.dumps(d))
        scrivi(d["segreti"], f"IDENTITA_TOKEN_GESTIONE={finto_authentik.TOKEN}\n")
        os.chmod(d["segreti"], 0o600)
        lib.scrivi_json(os.path.join(d["lavoro"], "installati.json"),
                        {m: {"quando": 1, "acceso": True} for m in ("ingresso", "identita", "sistema")})
        os.makedirs(os.path.join(d["lavoro"], "assistente"))
        self.lavoro = d["lavoro"]
        self.ambiente = dict(os.environ, TAKIT_PROVA_AUTHENTIK=f"127.0.0.1:{self.ak.porta}",
                             TAKIT_PROVA_GRUPPO=grp.getgrgid(os.getegid()).gr_name)

    def lancia(self, *argomenti):
        return subprocess.run([sys.executable, os.path.join(MODULO, "servizi", "login.py"), *argomenti,
                               "--impianto", self.file], env=self.ambiente, capture_output=True, text=True, timeout=60)

    def test_collega_e_scollega(self):
        r = self.lancia("collega", "--base", "https://mcp.lab.esempio.org")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        S = self.ak.stato
        p = next(iter(S["provider"].values()))
        self.assertEqual(p["redirect_uris"], [{"matching_mode": "strict", "url": "https://mcp.lab.esempio.org/callback"}])
        self.assertEqual(p["client_type"], "confidential")
        self.assertEqual(S["app"]["takit-assistente"]["meta_launch_url"], "blank://blank")
        self.assertEqual([b["group"] for b in S["legami"]], ["g-adm"])
        codici = carica(os.path.join(self.lavoro, "assistente", "login.json"))
        self.assertEqual(codici["client_secret"], p["client_secret"])
        self.assertTrue(codici["autorizza"].startswith("https://authentik.lab.esempio.org/application/o/"))
        self.assertEqual(os.stat(os.path.join(self.lavoro, "assistente", "login.json")).st_mode & 0o777, 0o640)
        self.assertNotIn(p["client_secret"], r.stdout)
        # rilanciato non duplica niente
        self.assertEqual(self.lancia("collega", "--base", "https://mcp.lab.esempio.org").returncode, 0)
        self.assertEqual((len(S["provider"]), len(S["legami"])), (1, 1))
        r = self.lancia("scollega")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((S["provider"], S["app"]), ({}, {}))
        self.assertFalse(os.path.exists(os.path.join(self.lavoro, "assistente", "login.json")))

    def test_le_unita_scritte_da_installa(self):
        with open(os.path.join(MODULO, "servizi", "installa.sh"), encoding="utf-8") as f:
            testo = f.read()
        for voce in ("User=$UTENTE", "NoNewPrivileges=yes", "ProtectSystem=strict", "CapabilityBoundingSet=\n",
                     "ReadWritePaths=$LAVORO/assistente/richieste", "takit_console.py assistente --impianto"):
            self.assertIn(voce, testo)
        # il servizio senza privilegi non scrive nella cartella dello stack ne' nei segreti
        self.assertNotIn("ReadWritePaths=$TAKIT_RADICE", testo)


if __name__ == "__main__":
    unittest.main()
