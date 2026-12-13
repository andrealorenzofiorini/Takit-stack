"""Prove dei pulsanti che chiedono qualcosa e lasciano un file (formato 4 delle schede).

Un'azione puo' chiedere una password scelta dall'amministratore e consegnargli un file da scaricare una volta
sola. Qui si prova che la password non resta da nessuna parte e che il file si scarica davvero una volta.
Tutto gira in cartelle temporanee; l'ultima classe usa openssl vero sul file del modulo TAK Server.
"""
import http.client
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as attrezzi  # noqa: E402
import takit_console as c  # noqa: E402

PASSWORD = 'Una-Frase $Con "segni" 42'
# il file finto: legge la password dall'ingresso, la stampa (non dovrebbe: serve a provare che viene nascosta)
# e lascia un file dove la console gli dice
FILE_CONSEGNA = """#!/bin/bash
IFS= read -r scritta
echo "== In breve"
echo "ho letto: $scritta"
echo "argomenti: $*"
[ -n "${NIENTE_FILE:-}" ] || printf 'contenuto-del-file' > "$TAKIT_CONSEGNA"
[ ! -e "$TAKIT_CARTELLA_MODULO/fallisci" ] || exit 3
[ ! -e "$TAKIT_CARTELLA_MODULO/niente-file" ] || rm -f "$TAKIT_CONSEGNA"
"""
CAMPO = {"id": "password", "nome": "Password del file", "descrizione": "Serve per aprirlo.", "tipo": "password-nuova"}
CONSEGNA = {"nome": "certificato.p12", "descrizione": "Un file.", "minuti": 15}


def azione(**cambi):
    base = {"id": "dammi", "nome": "Dammi il file", "descrizione": "Lo prepara.", "file": "azioni/dammi.sh",
            "argomenti": [], "chiede": [dict(CAMPO)], "consegna": dict(CONSEGNA)}
    base.update(cambi)
    return base


def stack(formato=4, azioni=None):
    s = finto.stack_buono()
    s["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=formato,
                                        azioni=[azione()] if azioni is None else azioni)
    return s


def repository(prova, s=None):
    return finto.scrivi_repository(prova, s or stack(), grezzi={"moduli/copie/azioni/dammi.sh": FILE_CONSEGNA})


def impianto(prova, radice):
    imp = c.Impianto("centrale", radice=radice, dominio="esempio.org", lavoro=finto.cartella_temporanea(prova))
    for d in (c.LAVORI, c.TMP, c.ESITI):
        os.makedirs(imp.p(*d))
    return imp


def lavoro(campi=None, lid="0123456789abcdef"):
    d = {"tipo": "azione", "id": lid, "utente": "anna", "modulo": "copie", "azione": "dammi"}
    if campi is not None:
        d["campi"] = campi
    return d


def prendi(servizio, gettone):
    """Come lo da' il servizio web: apre il file, lo legge tutto, dice che e' arrivato. (codice, dati, contenuto)"""
    codice, dati, file = servizio.apri_consegna(gettone)
    if file is None:
        return codice, dati, b""
    with file:
        corpo = file.read()
    servizio.consegnato(gettone, True)
    return codice, dati, corpo


def tutto_il_testo(cartella):
    """Tutto quello che sta scritto sotto una cartella, per cercarci una password."""
    pezzi = []
    for dove, _, nomi in os.walk(cartella):
        for n in nomi:
            with open(os.path.join(dove, n), "rb") as f:
                pezzi.append(f.read())
    return b"\n".join(pezzi).decode("utf-8", "replace")


class Formato4(unittest.TestCase):
    def errori(self, s):
        return controlla.carica(repository(self, s)).errori

    def test_un_azione_puo_chiedere_una_password_e_consegnare_un_file(self):
        self.assertEqual(self.errori(stack()), [])

    def test_nei_formati_vecchi_quelle_voci_non_ci_sono(self):
        errori = self.errori(stack(formato=3))
        self.assertTrue(any("'chiede'" in e and "formato 4" in e for e in errori), errori)
        self.assertTrue(any("'consegna'" in e and "formato 4" in e for e in errori), errori)

    def test_le_schede_dei_formati_vecchi_restano_valide(self):
        for formato in (2, 3):
            with self.subTest(formato=formato):
                pulita = {k: v for k, v in azione().items() if k not in ("chiede", "consegna")}
                self.assertEqual(self.errori(stack(formato=formato, azioni=[pulita])), [])

    def test_i_campi_scritti_male_si_rifiutano(self):
        sbagliati = (
            [], "password", [dict(CAMPO, tipo="numero")], [dict(CAMPO, id="Pass word")], [dict(CAMPO), dict(CAMPO)],
            [dict(CAMPO, nome="")], [dict(CAMPO, altro=1)], [{k: v for k, v in CAMPO.items() if k != "descrizione"}],
            [dict(CAMPO, id=f"campo-{i}") for i in range(9)], [dict(CAMPO, esempio="")], [dict(CAMPO, esempio=12)],
        )
        for chiede in sbagliati:
            with self.subTest(chiede=chiede):
                self.assertNotEqual(self.errori(stack(azioni=[azione(chiede=chiede)])), [])

    def test_una_consegna_scritta_male_si_rifiuta(self):
        sbagliate = ("file.p12", dict(CONSEGNA, nome="../etc/passwd"), dict(CONSEGNA, nome='a"b.p12'),
                     dict(CONSEGNA, minuti=0), dict(CONSEGNA, minuti=600), dict(CONSEGNA, minuti=True),
                     dict(CONSEGNA, minuti="15"), dict(CONSEGNA, altro=1), {"nome": "a.p12", "minuti": 5})
        for consegna in sbagliate:
            with self.subTest(consegna=consegna):
                self.assertNotEqual(self.errori(stack(azioni=[azione(consegna=consegna)])), [])

    def test_un_modulo_puo_chiedere_all_ingresso_un_certificato_pubblico(self):
        def con(formato=4, **indirizzo):
            s = finto.stack_buono()
            base = {"tipo": "sottodominio", "valore": "server", "accesso": "certificato", "certificato_pubblico": True}
            base.update(indirizzo)
            s["moduli"]["identita"].update(formato=formato, indirizzi=[base])
            return self.errori(s)
        self.assertEqual(con(), [])
        for sbagliato in ({"formato": 3}, {"certificato_pubblico": "si"}, {"certificato_pubblico": False}, {"accesso": "login"},
                          {"accesso": "pubblico"}, {"tipo": "porta", "valore": 8446}):
            with self.subTest(sbagliato=sbagliato):
                errori = con(**sbagliato)
                self.assertTrue(any("'certificato_pubblico'" in e for e in errori), errori)

    def test_quello_che_un_formato_aggiunge_vale_anche_nei_successivi(self):
        m = finto.modulo("x", formato=4, servizi={"file": "servizi/compose.yaml"})
        self.assertTrue(attrezzi.ha_servizi(m))
        self.assertTrue(controlla.almeno(m, 2) and controlla.almeno(m, 3) and controlla.almeno(m, 4))
        self.assertFalse(controlla.almeno(finto.modulo("x", formato=3), 4))
        for strano in (True, "4", 99, None):     # 99: un formato che non esiste ancora
            self.assertFalse(controlla.almeno(finto.modulo("x", formato=strano), 1))

    def test_un_modulo_puo_fare_domande_all_installazione(self):
        domande = [{"id": "ente", "nome": "Ente", "descrizione": "", "tipo": "testo", "esempio": "CNSAS"},
                   {"id": "paese", "nome": "Paese", "descrizione": "", "tipo": "paese"},
                   {"id": "autorita", "nome": "Nome", "descrizione": "", "tipo": "nome"}]

        def errori(formato, chiede):
            s = finto.stack_buono()
            s["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=formato,
                                                servizi={"file": "servizi/compose.yaml", "chiede": chiede})
            radice = finto.scrivi_repository(self, s, grezzi={"moduli/copie/servizi/compose.yaml": "services: {}\n"})
            return controlla.carica(radice).errori

        self.assertEqual(errori(4, domande), [])
        self.assertTrue(any("formato 4" in e for e in errori(3, domande)))
        # le risposte restano scritte: una password non si puo' chiedere qui
        self.assertNotEqual(errori(4, [dict(CAMPO)]), [])
        self.assertNotEqual(errori(4, []), [])
        self.assertNotEqual(errori(4, [dict(domande[0], tipo="numero")]), [])

    def test_i_campi_che_restano_scritti_accettano_solo_quello_che_tutti_leggono_uguale(self):
        buoni = (("testo", "CNSAS"), ("testo", "Stazione di Varese"), ("testo", "XIX Delegazione"), ("testo", "S. Maria-Nord"),
                 ("nome", "takit-radice"), ("nome", "CA123"), ("paese", "IT"))
        storti = (("testo", ""), ("testo", "Forlì"), ("testo", "A/B"), ("testo", "a=b"), ("testo", " Varese"), ("testo", "Due  spazi"),
                  ("testo", "x" * 65), ("testo", "virgola, qui"), ("nome", "con spazio"), ("nome", "abc"), ("nome", "x" * 41),
                  ("nome", "radice_1"), ("paese", "it"), ("paese", "ITA"), ("paese", "I"), ("altro", "x"), ("testo", 12))
        for tipo, valore in buoni:
            with self.subTest(tipo=tipo, valore=valore):
                self.assertEqual(c.difetto_del_campo(tipo, valore), "")
        for tipo, valore in storti:
            with self.subTest(tipo=tipo, valore=valore):
                self.assertNotEqual(c.difetto_del_campo(tipo, valore), "")

    def test_il_formato_4_resta_valido_anche_ora_che_le_schede_nuove_nascono_nel_5(self):
        self.assertIn(4, controlla.FORMATI)
        self.assertGreaterEqual(controlla.FORMATO, 4)


class CampiEConsegna(unittest.TestCase):
    """Chi lavora: la password arriva al file e non resta da nessuna parte; il file si scarica una volta."""

    def setUp(self):
        self.radice = repository(self)
        self.imp = impianto(self, self.radice)
        self.servizio = c.Servizio(self.imp)

    def segno(self, nome):
        with open(os.path.join(self.radice, "moduli", "copie", nome), "w") as f:
            f.write("")

    def test_lo_stato_dice_che_cosa_chiede_e_che_cosa_consegna_il_pulsante(self):
        a = c.genera_stato(self.imp)["moduli"][2]["azioni"][0]
        self.assertEqual(a["chiede"], [CAMPO])
        self.assertEqual(a["consegna"], dict(CONSEGNA, massimo_mb=64))      # prima del formato 11, 64 MB

    def test_la_password_arriva_al_file_e_non_resta_scritta_da_nessuna_parte(self):
        esito = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("ho letto: •••", esito["uscita"])          # il file l'ha ricevuta, e il risultato la nasconde
        self.assertNotIn("campi", esito)
        c.scrivi_stato(self.imp)
        self.assertNotIn(PASSWORD, tutto_il_testo(self.imp.lavoro))
        self.assertNotIn(PASSWORD, json.dumps(c.genera_stato(self.imp)))

    def test_un_nome_scritto_in_un_campo_si_vede_nel_risultato_la_password_no(self):
        chi = {"id": "chi", "nome": "Nome utente", "descrizione": "", "tipo": "nome", "esempio": "mario-rossi"}
        s = stack(azioni=[azione(chiede=[chi, dict(CAMPO)])])
        self.radice = finto.scrivi_repository(self, s, grezzi={"moduli/copie/azioni/dammi.sh": (
            '#!/bin/bash\nIFS= read -r chi\nIFS= read -r parola\necho "== In breve"\necho "utente $chi pronto, password $parola"\n'
            "printf dato > \"$TAKIT_CONSEGNA\"\n")})
        self.imp = impianto(self, self.radice)
        esito = c.esegui_lavoro(self.imp, lavoro({"chi": "mario-rossi", "password": PASSWORD}))
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("utente mario-rossi pronto, password •••", esito["uscita"])     # i campi arrivano nell'ordine della scheda
        self.assertNotIn(PASSWORD, tutto_il_testo(self.imp.lavoro))

    def test_il_file_lasciato_si_scarica_una_volta_sola(self):
        esito = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))
        consegna = esito["consegna"]
        self.assertEqual((consegna["nome"], consegna["byte"]), ("certificato.p12", len("contenuto-del-file")))
        self.assertLessEqual(abs(consegna["scade"] - time.time() - 15 * 60), 5)
        self.assertIn("certificato.p12 è pronto", esito["uscita"])
        self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])       # dove l'ha scritto il file non resta nulla
        self.assertEqual(self.servizio.esito(esito["id"])[1]["consegna"]["pronta"], True)
        codice, dati, corpo = prendi(self.servizio, consegna["gettone"])
        self.assertEqual((codice, dati["nome"], corpo), (200, "certificato.p12", b"contenuto-del-file"))
        self.assertEqual(prendi(self.servizio, consegna["gettone"])[0], 410)       # la seconda volta non c'e' piu'
        self.assertEqual(self.servizio.esito(esito["id"])[1]["consegna"]["pronta"], False)
        self.assertFalse(any(c.e_lavoro_vero(n) for n in self.servizio.coda()))    # togliere il file non occupa la console
        c.cmd_lavora(self.imp)                                                      # chi lavora lo toglie dal server
        self.assertEqual(os.listdir(self.imp.p(*c.CONSEGNE)), [])

    def test_il_file_e_leggibile_solo_dal_servizio_web_e_dall_amministratore(self):
        esito = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))
        cartella = self.imp.p(*c.CONSEGNE)
        self.assertEqual(os.stat(cartella).st_mode & 0o777, 0o750)
        for n in os.listdir(cartella):
            self.assertEqual(os.stat(os.path.join(cartella, n)).st_mode & 0o777, 0o640, n)
        self.assertEqual(os.stat(self.imp.p(*c.PREPARAZIONE)).st_mode & 0o777, 0o700)
        self.assertTrue(esito["consegna"]["gettone"])

    def test_scaduto_il_tempo_il_file_non_si_scarica_e_viene_tolto(self):
        gettone = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))["consegna"]["gettone"]
        scheda = self.imp.p(*c.CONSEGNE, gettone + ".json")
        voce = c.leggi_json(scheda)
        voce["scade"] = int(time.time()) - 1
        c.scrivi_json(scheda, voce)
        self.assertEqual(prendi(self.servizio, gettone)[0], 410)
        c.cmd_lavora(self.imp)
        self.assertEqual(os.listdir(self.imp.p(*c.CONSEGNE)), [])

    def test_premere_di_nuovo_il_pulsante_toglie_il_file_di_prima(self):
        primo = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))["consegna"]["gettone"]
        secondo = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}, lid="fedcba9876543210"))["consegna"]["gettone"]
        self.assertNotEqual(primo, secondo)
        self.assertEqual(prendi(self.servizio, primo)[0], 410)
        self.assertEqual(prendi(self.servizio, secondo)[0], 200)

    def test_un_gettone_inventato_o_storto_non_da_niente(self):
        c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))
        for gettone in ("", "0" * 32, "../stato", "0" * 31, "G" * 32):
            with self.subTest(gettone=gettone):
                self.assertIn(prendi(self.servizio, gettone)[0], (400, 410))

    def test_se_il_file_fallisce_o_non_lascia_nulla_non_c_e_consegna(self):
        self.segno("fallisci")
        esito = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}))
        self.assertEqual(esito["codice"], 3)
        self.assertNotIn("consegna", esito)
        self.assertEqual(os.listdir(self.imp.p(*c.PREPARAZIONE)), [])
        self.assertFalse(os.path.exists(self.imp.p(*c.CONSEGNE)) and os.listdir(self.imp.p(*c.CONSEGNE)))
        os.unlink(os.path.join(self.radice, "moduli", "copie", "fallisci"))
        self.segno("niente-file")
        esito = c.esegui_lavoro(self.imp, lavoro({"password": PASSWORD}, lid="fedcba9876543210"))
        self.assertEqual(esito["codice"], 1)
        self.assertIn("senza produrre il file previsto", esito["uscita"])
        self.assertNotIn("consegna", esito)

    def test_chi_lavora_ricontrolla_i_campi(self):
        for campi, perche in ((None, "mancanti"), ({}, "mancanti"), ({"password": "corta"}, "almeno 12"),
                              ({"password": PASSWORD, "altro": "x" * 12}, "mancanti"),
                              ({"password": "Perché-no-42-sì"}, "senza accento"),
                              ({"password": "password-di-prova-42X"}, "ovvie")):
            with self.subTest(campi=campi):
                esito = c.esegui_lavoro(self.imp, lavoro(campi))
                if esito is None:           # una richiesta fatta male non viene nemmeno letta
                    continue
                self.assertEqual(esito["codice"], 2)
                self.assertIn(perche, esito["uscita"])
        self.assertFalse(os.path.exists(self.imp.p(*c.CONSEGNE)))

    def test_una_richiesta_con_campi_storti_non_e_una_richiesta(self):
        for campi in ({"password": "una\nriga in più 42X"}, {"password": 12}, {"Pass word": PASSWORD}, [PASSWORD],
                      {"password": "x" * 200}, {f"campo-{i}": PASSWORD for i in range(9)}, {"password": "tab\tdentro 42X"}):
            with self.subTest(campi=campi):
                self.assertFalse(c.lavoro_valido(lavoro(campi)))
        self.assertTrue(c.lavoro_valido(lavoro({"password": PASSWORD})))
        self.assertTrue(c.lavoro_valido(lavoro()))

    def test_un_pulsante_che_non_chiede_nulla_non_accetta_campi(self):
        senza = {k: v for k, v in azione().items() if k not in ("chiede", "consegna")}
        imp = impianto(self, repository(self, stack(azioni=[senza])))
        esito = c.esegui_lavoro(imp, lavoro({"password": PASSWORD}))
        self.assertEqual(esito["codice"], 2)
        self.assertIn("non richiede dati", esito["uscita"])

    def test_le_righe_mostrate_mentre_lavora_non_mostrano_la_password(self):
        vivo = os.path.join(finto.cartella_temporanea(self), "vivo.txt")
        codice, uscita = attrezzi.lancia_e_segui(
            ["/bin/bash", "-c", 'IFS= read -r a; IFS= read -r b; echo "uno: $a"; echo "due: $b"; sleep 0.6; echo fine'],
            "/", {"PATH": os.environ["PATH"]}, vivo, ingresso=b"prima-riga-segreta\nseconda riga\n",
            nascosti={"x": "prima-riga-segreta"})
        self.assertEqual(codice, 0)
        self.assertIn("uno: prima-riga-segreta", uscita)      # il testo intero lo nasconde chi lo salva
        self.assertIn("due: seconda riga", uscita)
        with open(vivo) as f:
            mostrato = f.read()
        self.assertIn("uno: •••", mostrato)
        self.assertNotIn("prima-riga-segreta", mostrato)


class ServizioWeb(unittest.TestCase):
    """Dalla pagina: i campi si controllano subito, il file si scarica solo dalla pagina e una volta."""

    def setUp(self):
        self.imp = impianto(self, repository(self))
        c.cmd_lavora(self.imp)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), c.gestore_per(c.Servizio(self.imp)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def chiedi(self, metodo, percorso, corpo=None, **intestazioni):
        k = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        self.addCleanup(k.close)
        k.request(metodo, percorso, body=None if corpo is None else json.dumps(corpo), headers=intestazioni)
        r = k.getresponse()
        grezzo = r.read()
        if r.getheader("Content-Type", "").startswith("application/json"):
            return r.status, json.loads(grezzo.decode("utf-8")), r
        return r.status, grezzo, r

    def premi(self, campi=None, azione_="dammi", modulo="copie"):
        corpo = {"modulo": modulo, "azione": azione_}
        if campi is not None:
            corpo["campi"] = campi
        return self.chiedi("POST", "/api/azione", corpo, **{"X-Authentik-Username": "anna", "X-Takit-Console": "1"})[:2]

    def test_ogni_risposta_porta_le_regole_di_sicurezza_della_pagina(self):
        for percorso in ("/", "/api/stato", "/non-esiste"):
            _, _, r = self.chiedi("GET", percorso, **{"X-Authentik-Username": "anna"})
            politica = r.getheader("Content-Security-Policy") or ""
            for regola in ("default-src 'self'", "connect-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "base-uri 'none'"):
                self.assertIn(regola, politica, percorso)
            self.assertEqual((r.getheader("X-Frame-Options"), r.getheader("Referrer-Policy"), r.getheader("X-Content-Type-Options")),
                             ("DENY", "no-referrer", "nosniff"), percorso)
            self.assertTrue((r.getheader("Strict-Transport-Security") or "").startswith("max-age="), percorso)
        # la pagina non chiede niente fuori dalla console: nessun indirizzo esterno da cui caricare qualcosa
        pagina = self.chiedi("GET", "/", **{"X-Authentik-Username": "anna"})[1].decode("utf-8")
        import re as _re
        self.assertEqual(_re.findall(r'(?:src|href)="(https?://[^"]+)"', pagina), [])

    def test_la_pagina_non_trasforma_mai_un_testo_in_html_o_in_programma(self):
        """Quello che arriva dal server entra nella pagina solo come testo: l'unico HTML scritto a mano sono le
        icone dei moduli e i segni dei pulsanti (dalla alfa.28), che vengono da due tabelle della pagina stessa e non
        dal server: un nome che non c'e' nella tabella prende il disegno di riserva."""
        import re as _re
        pagina = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "console", "pagina.html"),
                      encoding="utf-8").read()
        for vietato in ("insertAdjacentHTML", "outerHTML", "document.write", "eval(", "new Function", "setTimeout(\"",
                        "setInterval(\"", "javascript:"):
            self.assertNotIn(vietato, pagina)
        usi = [r.strip() for r in pagina.splitlines() if "innerHTML" in r]
        self.assertEqual(len(usi), 2, usi)
        for tabella, riserva in (("ICONE", "cubo"), ("GLIFI", "azione")):
            regola = rf"innerHTML=Object\.prototype\.hasOwnProperty\.call\({tabella},nome\)\?{tabella}\[nome\]:{tabella}\.{riserva};"
            self.assertEqual(len([u for u in usi if _re.search(regola, u)]), 1, (tabella, usi))

    def test_dentro_un_app_il_file_non_si_consuma(self):
        """Andrea, 24/11/2026, dal telefono: "da Chrome riesco a scaricarlo. Da Google no". Il browser interno dell'app
        Google non salva il file, e il file si scarica una volta sola: li' la pagina non lo chiede nemmeno."""
        import re as _re
        import subprocess as _sp
        pagina = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "console", "pagina.html"),
                      encoding="utf-8").read()
        riga = next(r for r in pagina.splitlines() if r.startswith("const DENTRO_UN_APP="))
        regola = _re.search(r"=/(.*)/\.test\(", riga).group(1)
        prova = ("const re=new RegExp(process.argv[1]);for(const ua of process.argv.slice(2))"
                 "console.log(re.test(ua)?'app':'browser');")
        agenti = {
            "app": ["Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) GSA/350.0.719066802 Mobile/15E148 Safari/604.1",
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/440.0.0.33.116]",
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 312.0.0.32.112 (iPhone14,5)",
                    "Mozilla/5.0 (Linux; Android 14; Pixel 8; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/131.0.0.0 Mobile Safari/537.36"],
            "browser": ["Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/131.0.6778.73 Mobile/15E148 Safari/604.1",
                        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
                        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
                        "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"]}
        if shutil.which("node"):
            for atteso, elenco in agenti.items():
                r = _sp.run(["node", "-e", prova, regola.replace("\\/", "/")] + elenco, capture_output=True, text=True)
                self.assertEqual(r.stdout.split(), [atteso] * len(elenco), (atteso, r.stderr))
        # dentro un'app la riga dice che cosa fare, con l'indirizzo da copiare, e non c'e' il pulsante che scarica
        blocco = pagina[pagina.index("function bloccoConsegna(e){"):pagina.index("function cartaRisultato(e){")]
        dentro = blocco[blocco.index("if(DENTRO_UN_APP){"):]
        self.assertLess(dentro.index("return z;}"), dentro.index('el("button","deciso","Scarica "+c.nome)'))
        self.assertIn("Da questa app i file non vengono salvati: scaricandolo da qui andrebbe perso.", dentro)
        self.assertIn("Aprire la console in Chrome o Safari", dentro)
        self.assertIn('bottoneCopia("Copia l\'indirizzo della console",dove,"deciso")', dentro)
        self.assertIn('const dove=location.origin+location.pathname, i=el("p","mono",dove);i.style.userSelect="all";', dentro)

    def test_i_campi_sbagliati_si_dicono_subito_e_non_entrano_in_coda(self):
        for campi, perche in ((None, "mancanti"), ({"password": "corta"}, "almeno 12"),
                              ({"password": "Perché-no-42-sì"}, "senza accento"),
                              ({"password": "aaaaaaaaaaaaaaaa"}, "ripetizioni"), ({"password": PASSWORD, "in-piu": "x"}, "mancanti")):
            with self.subTest(campi=campi):
                codice, risposta = self.premi(campi)
                self.assertEqual(codice, 400)
                self.assertIn(perche, risposta["errore"])
        self.assertEqual(os.listdir(self.imp.p(*c.LAVORI)), [])

    def test_dalla_pagina_al_file_scaricato(self):
        codice, risposta = self.premi({"password": PASSWORD})
        self.assertEqual(codice, 200, risposta)
        c.cmd_lavora(self.imp)
        self.assertNotIn(PASSWORD, tutto_il_testo(self.imp.lavoro))      # nemmeno la richiesta resta sul disco
        chi = {"X-Authentik-Username": "anna"}
        codice, esito, _ = self.chiedi("GET", "/api/esito?id=" + risposta["id"], **chi)
        self.assertEqual((codice, esito["codice"], esito["consegna"]["pronta"]), (200, 0, True))
        dove = "/api/consegna?id=" + esito["consegna"]["gettone"]
        # un collegamento qualsiasi, o un altro sito, non lo consuma: lo chiede solo la pagina
        self.assertEqual(self.chiedi("GET", dove)[0], 403)
        self.assertEqual(self.chiedi("GET", dove, **chi)[0], 403)
        self.assertEqual(self.chiedi("GET", dove, Origin="https://altro.esempio.org", **{"X-Takit-Console": "1"}, **chi)[0], 403)
        codice, corpo, r = self.chiedi("GET", dove, **{"X-Takit-Console": "1"}, **chi)
        self.assertEqual((codice, corpo), (200, b"contenuto-del-file"))
        self.assertEqual(r.getheader("Content-Disposition"), 'attachment; filename="certificato.p12"')
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        codice, risposta, _ = self.chiedi("GET", dove, **{"X-Takit-Console": "1"}, **chi)
        self.assertEqual(codice, 410)
        self.assertIn("già scaricato", risposta["errore"])
        self.assertEqual(self.chiedi("GET", "/api/stato", **chi)[1]["in_coda"], False)
        c.cmd_lavora(self.imp)
        self.assertEqual(os.listdir(self.imp.p(*c.CONSEGNE)), [])

    def test_i_pulsanti_di_sempre_non_accettano_campi(self):
        self.assertEqual(self.premi({"password": PASSWORD}, azione_="sistema-installa")[0], 404)
        s = stack(azioni=[{k: v for k, v in azione().items() if k not in ("chiede", "consegna")}])
        imp = impianto(self, repository(self, s))
        c.cmd_lavora(imp)
        servizio = c.Servizio(imp)
        self.assertEqual(servizio.azione({"modulo": "copie", "azione": "dammi", "campi": {"password": PASSWORD}}, "anna")[0], 400)
        self.assertEqual(servizio.azione({"modulo": "copie", "azione": "dammi"}, "anna")[0], 200)


@unittest.skipUnless(shutil.which("openssl"), "serve openssl")
class CertificatoDellAmministratore(unittest.TestCase):
    """Il file vero del modulo TAK Server, con openssl vero e un'autorita' fatta apposta come la fa il pacchetto."""
    SEGRETO = "segreto-del-server-123"

    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.files = os.path.join(base, "dati", "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        os.makedirs(self.files)
        self.segreti = os.path.join(base, "segreti.env")
        self.esce = os.path.join(base, "esce.p12")
        self.ambiente = {"PATH": os.environ["PATH"], "TAKIT_DATI": os.path.join(base, "dati"), "TAKIT_SEGRETI": self.segreti,
                         "TAKIT_CONSEGNA": self.esce, "TAKIT_DOMINIO": "lab.esempio.org"}
        with open(self.segreti, "w") as f:
            f.write(f"TAK_DB_PASSWORD=altro-segreto-456\nTAK_CERT_PASSWORD={self.SEGRETO}\n")

    def openssl(self, *argomenti, **ambiente):
        return subprocess.run(["openssl", *argomenti], cwd=self.files, capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], **ambiente})

    def certificati(self):
        """Un'autorita' e il certificato "admin", con gli stessi passi di makeCert.sh del pacchetto."""
        p = "pass:" + self.SEGRETO
        passi = (("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "ca-do-not-share.key", "-passout", p, "-x509",
                  "-days", "30", "-out", "ca.pem", "-subj", "/C=IT/O=TAK/CN=takit-ca"),
                 ("req", "-new", "-newkey", "rsa:2048", "-sha256", "-keyout", "admin.key", "-passout", p, "-out", "admin.csr",
                  "-subj", "/C=IT/O=TAK/CN=admin"),
                 ("x509", "-sha256", "-req", "-days", "20", "-in", "admin.csr", "-CA", "ca.pem", "-CAkey", "ca-do-not-share.key",
                  "-out", "admin.pem", "-set_serial", "0x1234", "-passin", p))
        for passo in passi:
            r = self.openssl(*passo)
            self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.files, "ca.pem")) as ca, open(os.path.join(self.files, "admin.pem"), "a") as admin:
            admin.write(ca.read())

    def lancia(self, ingresso=PASSWORD + "\n"):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "certificato-amministratore.sh")],
                              input=ingresso, env=self.ambiente, capture_output=True, text=True)

    def test_il_certificato_consegnato_si_apre_con_la_password_scelta_e_solo_con_quella(self):
        self.certificati()
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.stat(self.esce).st_mode & 0o777, 0o600)
        dentro = self.openssl("pkcs12", "-in", self.esce, "-passin", "env:P", "-info", "-nodes", P=PASSWORD)
        self.assertEqual(dentro.returncode, 0, dentro.stderr)
        # i nomi, senza spazi: le versioni di openssl li scrivono in modi diversi. Qui non si stampa mai tutto
        # quello che c'e' dentro, nemmeno quando una prova fallisce: c'e' una chiave, anche se fatta per la prova
        soggetti = [s.replace(" ", "") for s in re.findall(r"^subject=(.*)$", dentro.stdout, re.M)]
        self.assertEqual(len(soggetti), 2, soggetti)
        self.assertTrue(soggetti[0].endswith("CN=admin"), soggetti)          # il certificato dell'amministratore
        self.assertTrue(soggetti[1].endswith("CN=takit-ca"), soggetti)       # e quello dell'autorita' che lo ha firmato
        self.assertTrue("PRIVATE KEY" in dentro.stdout, "nel file manca la chiave")
        self.assertTrue("pbeWithSHA1And3-KeyTripleDES-CBC" in dentro.stdout + dentro.stderr,
                        "la cifratura non e' quella che importano tutti")
        self.assertNotEqual(self.openssl("pkcs12", "-in", self.esce, "-passin", "pass:" + self.SEGRETO, "-noout").returncode, 0)
        for segreto in (PASSWORD, self.SEGRETO, "altro-segreto-456"):
            self.assertNotIn(segreto, r.stdout + r.stderr)
        self.assertIn("https://takserver.lab.esempio.org:8443", r.stdout)
        self.assertRegex(r.stdout, r"Vale fino al \d{1,2}/\d{1,2}/\d{4}\.")
        self.assertNotIn("\n!", r.stdout)       # un risultato riuscito non porta avvisi: la pagina lo mostrerebbe a meta'

    def test_senza_certificati_senza_password_o_senza_segreto_si_ferma_e_non_lascia_file(self):
        r = self.lancia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("prima va installato il TAK Server", r.stdout)
        self.certificati()
        r = self.lancia(ingresso="")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non è arrivata la password", r.stdout)
        with open(self.segreti, "w") as f:
            f.write("TAK_CERT_PASSWORD=un-segreto-sbagliato-999\n")
        r = self.lancia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("non sono riuscito a preparare il certificato", r.stdout)
        self.assertNotIn("un-segreto-sbagliato-999", r.stdout + r.stderr)
        self.assertFalse(os.path.exists(self.esce))

    def test_la_scheda_vera_del_tak_server_ha_il_pulsante(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            m = json.load(f)
        a = next(x for x in m["azioni"] if x["id"] == "certificato-amministratore")
        self.assertEqual((m["formato"], a["chiede"][0]["tipo"], a["consegna"]["nome"]),
                         (15, "password-nuova", "amministratore-takserver.p12"))
        self.assertTrue(attrezzi.ha_servizi(m))


DOCKER_DEI_PROGRAMMI = """#!/bin/bash
# Docker finto: "run" fa quello che fa makeCert.sh client <nome> (un certificato firmato dall'autorita' di prova),
# "exec" annota come viene registrato nel TAK Server.
Q="$(dirname "$0")"
case "$1" in
  inspect) [ ! -f "$Q/spento" ] ;;
  image) exit 0 ;;
  run) cd "$FILES_DI_PROVA" || exit 9
       openssl req -new -newkey rsa:2048 -sha256 -keyout "$NOME.key" -passout "pass:$CAPASS" -out "$NOME.csr" -subj "/C=IT/O=TAK/CN=$NOME" 2>/dev/null || exit 8
       openssl x509 -sha256 -req -days 20 -in "$NOME.csr" -CA ca.pem -CAkey ca-do-not-share.key -out "$NOME.pem" -set_serial 0x77 -passin "pass:$CAPASS" 2>/dev/null || exit 7 ;;
  exec) [ -f "$Q/non-registra" ] && exit 1
        shift; while [ "$1" = "-e" ]; do echo "$2" >> "$Q/registrato"; shift 2; done; echo "$*" >> "$Q/registrato" ;;
esac
"""


class CertificatoPerUnProgramma(CertificatoDellAmministratore):
    """Il pulsante "Crea il certificato per un programma": openssl vero, autorita' di prova, Docker finto."""

    def setUp(self):
        super().setUp()
        self.certificati()
        base = os.path.dirname(self.segreti)
        self.docker = os.path.join(base, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER_DEI_PROGRAMMI)
        os.chmod(self.docker, 0o755)
        self.ambiente.update(TAKIT_DOCKER=self.docker, FILES_DI_PROVA=self.files, TAKIT_ATTESA_PARTI="0",
                             TAKIT_RISPOSTA_ORGANIZZAZIONE="CNSAS", TAKIT_RISPOSTA_UNITA="Stazione", TAKIT_RISPOSTA_CITTA="Varese",
                             TAKIT_RISPOSTA_REGIONE="Lombardia", TAKIT_RISPOSTA_PAESE="IT", TAKIT_RISPOSTA_RADICE="takit-radice",
                             TAKIT_RISPOSTA_INTERMEDIA="takit-intermedia")
        self.base = base

    def crea(self, nome="ponte-meshtastic", canale="PROVA Squadra", password=PASSWORD, cosa="scrive e legge"):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "certificato-programma.sh")],
                              input=f"{nome}\n{canale}\n{cosa}\n{password}\n", env=self.ambiente, capture_output=True, text=True)

    def registrato(self):
        try:
            with open(os.path.join(self.base, "registrato")) as f:
                return f.read()
        except OSError:
            return ""

    def test_crea_registra_in_un_solo_canale_e_consegna(self):
        r = self.crea()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('legge e scrive nel solo canale "PROVA Squadra". Non è amministratore.', r.stdout)
        self.assertEqual(os.stat(self.esce).st_mode & 0o777, 0o600)
        # nel TAK Server: il comando della guida, con il canale; mai "-A" (amministratore)
        scritto = self.registrato()
        self.assertIn("CANALE=PROVA Squadra", scritto)
        self.assertIn('UserManager.jar certmod -g "$CANALE" "certs/files/$NOME.pem"', scritto)
        self.assertNotIn("certmod -A", scritto)
        # il file si apre con la password scelta e porta anche l'autorita'
        dentro = self.openssl("pkcs12", "-in", self.esce, "-passin", "env:P", "-nokeys", P=PASSWORD)
        self.assertEqual(dentro.returncode, 0, dentro.stderr)
        self.assertEqual(dentro.stdout.count("BEGIN CERTIFICATE"), 2)
        self.assertNotEqual(self.openssl("pkcs12", "-in", self.esce, "-passin", "pass:sbagliata", "-noout").returncode, 0)
        self.assertNotIn(PASSWORD, r.stdout + r.stderr)
        self.assertNotIn(self.SEGRETO, r.stdout + r.stderr)

    def test_un_programma_che_legge_soltanto(self):
        """L'Hub di ICARO in solo ascolto (decisione di Andrea del 16/11/2026): registrato con -og, guida 18.3."""
        r = self.crea(nome="icaro-hub", cosa="legge")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('legge (senza scrivere) nel solo canale "PROVA Squadra"', r.stdout)
        self.assertIn('UserManager.jar certmod -og "$CANALE"', self.registrato())
        r = self.crea(nome="sensore-due", cosa="manda dati")
        self.assertEqual(r.returncode, 1)
        self.assertIn("rispondi scrive, legge oppure scrive e legge", r.stdout)

    def test_premuto_di_nuovo_consegna_una_copia_senza_rifare_il_certificato(self):
        self.assertEqual(self.crea().returncode, 0)
        with open(os.path.join(self.files, "ponte-meshtastic.pem")) as f:
            primo = f.read()
        r = self.crea(canale="PROVA Main", password="Un-altra-password-lunga-42")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("il programma esiste già", r.stdout)
        with open(os.path.join(self.files, "ponte-meshtastic.pem")) as f:
            self.assertEqual(f.read(), primo)
        self.assertIn("CANALE=PROVA Main", self.registrato())

    def test_non_tocca_i_certificati_che_ci_sono_gia_e_rifiuta_i_nomi_dello_stack(self):
        for nome in ("admin", "takserver", "takit-servizi", "takit-intermedia", "Admin"):
            r = self.crea(nome=nome)
            self.assertEqual(r.returncode, 1, nome)
        open(os.path.join(self.files, "sensore-uno.pem"), "w").close()       # un certificato fatto a mano, non da questo pulsante
        r = self.crea(nome="sensore-uno")
        self.assertEqual(r.returncode, 1)
        self.assertIn("non è stato creato da questo pulsante", r.stdout)
        self.assertFalse(os.path.exists(self.esce))

    def test_i_campi_sbagliati_si_fermano_prima_di_fare_qualunque_cosa(self):
        for nome, canale, frase in (("ab", "PROVA", "da 5 a 40 caratteri"), ("ponte; rm -rf /", "PROVA", "da 5 a 40 caratteri"),
                                    ("ponte-uno", "-A", "il canale va scritto"), ("ponte-uno", "canale'; echo", "il canale va scritto")):
            r = self.crea(nome=nome, canale=canale)
            self.assertEqual(r.returncode, 1, (nome, canale))
            self.assertIn(frase, r.stdout)
        self.assertEqual(self.registrato(), "")
        self.assertFalse(os.path.exists(os.path.join(self.files, "ponte-uno.pem")))

    def test_se_il_tak_server_non_registra_non_consegna_niente(self):
        open(os.path.join(self.base, "non-registra"), "w").close()
        r = self.crea()
        self.assertEqual(r.returncode, 1)
        self.assertIn("il TAK Server non l'ha registrato", r.stdout)
        self.assertFalse(os.path.exists(self.esce))
        os.unlink(os.path.join(self.base, "non-registra"))
        open(os.path.join(self.base, "spento"), "w").close()
        self.assertIn("il TAK Server non è acceso", self.crea(nome="altro-programma").stdout)

    def togli(self, nome):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "azioni", "togli-programma.sh")],
                              input=nome + "\n", env=self.ambiente, capture_output=True, text=True)

    def test_togliere_l_accesso_a_un_programma_e_farlo_rientrare(self):
        self.assertEqual(self.crea().returncode, 0)
        r = self.togli("ponte-meshtastic")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('certmod -D "certs/files/$NOME.pem"', self.registrato())
        self.assertIn("- ponte-meshtastic: accesso tolto", r.stdout)
        self.assertIn("Non è una revoca", r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.files, "ponte-meshtastic.pem")))       # il certificato resta
        r = self.crea()                                                                         # rientra, con lo stesso certificato
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn('- ponte-meshtastic: canale "PROVA Squadra"', self.togli("un-nome-sbagliato").stdout)

    def test_non_toglie_quello_che_non_ha_creato_e_dice_che_cosa_c_e(self):
        for nome in ("admin", "takit-servizi", "non-esiste", "x; rm -rf /"):
            r = self.togli(nome)
            self.assertEqual(r.returncode, 1, nome)
            self.assertIn("(nessun programma creato da questa console)", r.stdout)
        self.assertNotIn("certmod -D", self.registrato())

    def test_la_scheda_chiede_nome_canale_e_password_e_consegna_il_file(self):
        with open(os.path.join(RADICE, "moduli", "nucleo-tak", "modulo.json"), encoding="utf-8") as f:
            a = next(x for x in json.load(f)["azioni"] if x["id"] == "certificato-programma")
        self.assertEqual([(k["id"], k["tipo"]) for k in a["chiede"]],
                         [("nome", "nome"), ("canale", "testo"), ("cosa", "testo"), ("password", "password-nuova")])
        self.assertEqual(a["consegna"]["nome"], "programma-takserver.p12")


# usa gli attrezzi della classe dell'amministratore (autorita' di prova, openssl), non le sue prove
for _nome in [n for n in dir(CertificatoDellAmministratore) if n.startswith("test_") and n not in CertificatoPerUnProgramma.__dict__]:
    setattr(CertificatoPerUnProgramma, _nome, None)


if __name__ == "__main__":
    unittest.main()
