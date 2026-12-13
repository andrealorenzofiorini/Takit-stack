"""Prove dei canali scelti da un elenco (2.4.0, formato 17 delle schede).

I canali che esistono sono i gruppi "tak_..." del login: li legge il giro di guardia (strumenti/canali.py), la console
li mette nel suo stato e nei campi "canali" la pagina li fa scegliere. Un campo che dice "ricorda" ritrova segnati i
canali dell'ultima volta riuscita. Qui il login e' un server finto: non serve nessun servizio vero.
"""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
import urllib.parse

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import canali  # noqa: E402
import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import prova_console as pc  # noqa: E402
import takit_console as c  # noqa: E402

CHIAVE = "chiave-di-prova-0123456789"
FILE_CANALI = """#!/bin/bash
IFS= read -r CANALI
IFS= read -r ALTRO
echo "== Canali"
echo "  ricevuti: [$CANALI] [$ALTRO]"
[ "$ALTRO" = "rompi" ] && exit 3
exit 0
"""


def login_finto(prova, gruppi, per_pagina=100, risposta=None):
    """Un login (Authentik) finto: /api/v3/core/groups/ con la chiave giusta, a pagine. Rende l'indirizzo e l'elenco
    delle richieste ricevute."""
    chieste = []

    class G(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):  # noqa: D401
            pass

        def do_GET(self):  # noqa: N802
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            chieste.append((u.path, q, self.headers.get("Authorization")))
            if risposta is not None:
                codice, corpo = risposta
            elif self.headers.get("Authorization") != f"Bearer {CHIAVE}":
                codice, corpo = 403, b'{"detail": "no"}'
            elif u.path != "/api/v3/core/groups/":
                codice, corpo = 404, b"{}"
            else:
                cerca, pagina = (q.get("search") or [""])[0], int((q.get("page") or ["1"])[0])
                trovati = [g for g in gruppi if cerca.lower() in g.lower()]
                pezzo = trovati[(pagina - 1) * per_pagina: pagina * per_pagina]
                codice, corpo = 200, json.dumps({
                    "pagination": {"next": pagina + 1 if pagina * per_pagina < len(trovati) else 0},
                    "results": [{"pk": str(i), "name": n} for i, n in enumerate(pezzo)]}).encode()
            self.send_response(codice)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), G)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    prova.addCleanup(server.server_close)
    prova.addCleanup(server.shutdown)
    return f"http://127.0.0.1:{server.server_address[1]}", chieste


class DaiGruppiAiCanali(unittest.TestCase):
    def test_solo_i_gruppi_tak_senza_i_ruoli_e_senza_doppioni(self):
        self.assertEqual(canali.dai_gruppi([
            "tak_Squadra", "authentik Admins", "tak_ROLE_ADMIN", "tak_PROVA Squadra", "tak_squadra", "tak_", "TAK_Altro",
            "tak_con,virgola", "tak_ due  spazi", None, 7, "tak_Direzione.Nord-1"]),
            ["Direzione.Nord-1", "PROVA Squadra", "Squadra"])

    def test_al_massimo_duecento(self):
        self.assertEqual(len(canali.dai_gruppi([f"tak_C{i:04d}" for i in range(500)])), canali.MASSIMO)


class LettiDalLogin(unittest.TestCase):
    def setUp(self):
        self.radice = pc.repository(self)
        self.imp = pc.impianto(self, self.radice)
        segreti = os.path.join(finto.cartella_temporanea(self), "segreti.env")
        with open(segreti, "w") as f:
            f.write(f"IDENTITA_TOKEN_GESTIONE={CHIAVE}\n")
        os.chmod(segreti, 0o600)
        self.imp = c.Impianto("centrale", radice=self.radice, dominio="esempio.org", lavoro=self.imp.lavoro, segreti=segreti)
        lib.scrivi_json(self.imp.p("installati.json"), {"identita": {"quando": 1, "acceso": True}}, 0o644)
        self.prima = os.environ.get("TAKIT_LOGIN_QUI")
        self.addCleanup(lambda: os.environ.pop("TAKIT_LOGIN_QUI", None) if self.prima is None
                        else os.environ.__setitem__("TAKIT_LOGIN_QUI", self.prima))

    def login(self, gruppi, **k):
        indirizzo, chieste = login_finto(self, gruppi, **k)
        os.environ["TAKIT_LOGIN_QUI"] = indirizzo
        return chieste

    def test_li_legge_con_la_chiave_dello_stack_e_li_lascia_alla_console(self):
        chieste = self.login(["tak_Squadra", "tak_ROLE_ADMIN", "authentik Admins", "tak_PROVA Squadra"])
        voce = canali.aggiorna(self.imp)
        self.assertEqual((voce["canali"], voce["errore"]), (["PROVA Squadra", "Squadra"], ""))
        self.assertEqual(chieste[0][2], f"Bearer {CHIAVE}")
        self.assertEqual(chieste[0][1]["search"], ["tak_"])
        self.assertEqual(chieste[0][1]["include_users"], ["false"])
        self.assertEqual(canali.noti(self.imp)["noti"], ["PROVA Squadra", "Squadra"])
        stato = c.genera_stato(self.imp)
        self.assertEqual(stato["canali"]["noti"], ["PROVA Squadra", "Squadra"])
        self.assertAlmostEqual(stato["canali"]["quando"], time.time(), delta=30)
        self.assertNotIn(CHIAVE, json.dumps(stato))

    def test_piu_pagine(self):
        chieste = self.login([f"tak_C{i:03d}" for i in range(7)], per_pagina=3)
        self.assertEqual(len(canali.aggiorna(self.imp)["canali"]), 7)
        self.assertEqual([q["page"] for _, q, _ in chieste], [["1"], ["2"], ["3"]])

    def test_se_il_login_non_risponde_l_elenco_e_vuoto_e_non_si_rompe_niente(self):
        os.environ["TAKIT_LOGIN_QUI"] = "http://127.0.0.1:9"                    # nessuno ascolta
        voce = canali.aggiorna(self.imp)
        self.assertEqual(voce["canali"], [])
        self.assertIn("non risponde", voce["errore"])
        self.assertEqual(c.genera_stato(self.imp)["canali"]["noti"], [])
        for risposta, perche in (((403, b"{}"), "risponde 403"), ((200, b"non json"), "non risponde"),
                                 ((200, b'{"results": 3}'), "non capisco")):
            self.login([], risposta=risposta)
            self.assertIn(perche, canali.aggiorna(self.imp)["errore"], risposta)

    def test_senza_login_installato_o_senza_chiave_non_chiede_niente(self):
        chieste = self.login(["tak_Squadra"])
        lib.scrivi_json(self.imp.p("installati.json"), {"identita": {"quando": 1, "acceso": False}}, 0o644)
        self.assertIn("spento", canali.aggiorna(self.imp)["errore"])
        lib.scrivi_json(self.imp.p("installati.json"), {}, 0o644)
        self.assertIn("non è installato", canali.aggiorna(self.imp)["errore"])
        self.assertEqual(chieste, [])
        senza = c.Impianto("centrale", radice=self.radice, dominio="esempio.org", lavoro=self.imp.lavoro)
        lib.scrivi_json(senza.p("installati.json"), {"identita": {"quando": 1, "acceso": True}}, 0o644)
        self.assertIn("manca la chiave", canali.aggiorna(senza)["errore"])
        self.assertEqual(chieste, [])

    def test_un_elenco_vecchio_non_si_propone(self):
        self.login(["tak_Squadra"])
        quando = canali.aggiorna(self.imp)["quando"]
        self.assertEqual(canali.noti(self.imp, quando + canali.VECCHIO_DOPO_S - 1)["noti"], ["Squadra"])
        self.assertEqual(canali.noti(self.imp, quando + canali.VECCHIO_DOPO_S + 1), {"noti": [], "quando": quando})
        lib.scrivi_json(self.imp.p(*canali.FILE), {"quando": "ieri", "canali": "Squadra"})
        self.assertEqual(canali.noti(self.imp), {"noti": [], "quando": 0})

    def test_il_giro_di_guardia_li_rilegge(self):
        self.login(["tak_Squadra"])
        self.assertFalse(os.path.exists(self.imp.p(*canali.FILE)))
        c.cmd_guardia(self.imp, acceso_da=3600, carico=[0.0, 0.0, 0.0])
        self.assertEqual(canali.noti(self.imp)["noti"], ["Squadra"])


class FormatoDiciassette(unittest.TestCase):
    """'ricorda' su un campo "canali" di un pulsante: solo dal formato 17, solo true, solo nei canali."""

    def errori(self, formato, campo, servizi=False):
        stack = finto.stack_buono()
        chiede = [dict({"id": "canali", "nome": "Canali", "descrizione": "", "tipo": "canali"}, **campo)]
        stack["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=formato,
                                                azioni=[pc.azione(chiede=chiede)])
        radice = finto.scrivi_repository(self, stack, grezzi={"moduli/copie/azioni/fai.sh": pc.FILE_AZIONE})
        return lib.carica_stack(c.Impianto("centrale", radice=radice, dominio="esempio.org",
                                           lavoro=finto.cartella_temporanea(self))).errori

    def test_dal_formato_17_si_puo_scrivere(self):
        self.assertEqual(self.errori(17, {"ricorda": True}), [])
        self.assertEqual(self.errori(17, {}), [])

    def test_prima_no_e_solo_true_e_solo_nei_canali(self):
        for formato, campo in ((16, {"ricorda": True}), (17, {"ricorda": False}), (17, {"ricorda": "si"}),
                               (17, {"ricorda": True, "tipo": "testo"})):
            e = self.errori(formato, campo)
            self.assertTrue(any("'ricorda' (dal formato 17" in x for x in e), (formato, campo, e))

    def test_il_formato_nuovo(self):
        self.assertEqual((controlla.FORMATO, controlla.FORMATI[-1]), (18, 18))


class LaConsoleRicorda(unittest.TestCase):
    def setUp(self):
        stack = finto.stack_buono()
        stack["moduli"]["copie"] = finto.modulo("copie", tipo="strumento", usa=["archivio-s3"], formato=17, azioni=[
            pc.azione("canali", nome="Canali del certificato", file="azioni/canali.sh", argomenti=[], chiede=[
                {"id": "canali", "nome": "Canali", "descrizione": "", "tipo": "canali", "ricorda": True},
                {"id": "altro", "nome": "Altro", "descrizione": "", "tipo": "testo"}]),
            pc.azione("federa", nome="Federa", file="azioni/canali.sh", argomenti=[], chiede=[
                {"id": "canali", "nome": "Canali", "descrizione": "", "tipo": "canali"},
                {"id": "altro", "nome": "Altro", "descrizione": "", "tipo": "testo"}])])
        self.radice = finto.scrivi_repository(self, stack, grezzi={"moduli/copie/azioni/canali.sh": FILE_CANALI})
        self.imp = pc.impianto(self, self.radice)

    def premi(self, aid, canali_scelti, altro="ok", lid="0123456789abcdef"):
        return c.esegui_lavoro(self.imp, dict(pc.lavoro("copie", aid, lid), campi={"canali": canali_scelti, "altro": altro}))

    def campo(self, aid):
        m = next(x for x in c.genera_stato(self.imp)["moduli"] if x["id"] == "copie")
        return next(a for a in m["azioni"] if a["id"] == aid)["chiede"][0]

    def test_ritrova_i_canali_dell_ultima_volta_riuscita(self):
        self.assertNotIn("risposta", self.campo("canali"))
        esito = self.premi("canali", "Squadra, PROVA Squadra")
        self.assertEqual(esito["codice"], 0, esito["uscita"])
        self.assertIn("ricevuti: [Squadra, PROVA Squadra] [ok]", esito["uscita"])
        self.assertEqual(self.campo("canali")["risposta"], "Squadra, PROVA Squadra")
        self.assertNotIn("ricorda", self.campo("canali"))                  # alla pagina va la risposta, non la regola
        # un pulsante non riuscito non cambia quello che si ricorda: i canali di adesso sono ancora quelli di prima
        self.assertEqual(self.premi("canali", "Direzione", altro="rompi", lid="1123456789abcdef")["codice"], 3)
        self.assertEqual(self.campo("canali")["risposta"], "Squadra, PROVA Squadra")
        self.assertEqual(self.premi("canali", "Direzione", lid="2123456789abcdef")["codice"], 0)
        self.assertEqual(self.campo("canali")["risposta"], "Direzione")

    def test_un_campo_che_non_lo_chiede_non_si_ricorda(self):
        self.assertEqual(self.premi("federa", "Squadra")["codice"], 0)
        self.assertNotIn("risposta", self.campo("federa"))
        self.assertFalse(os.path.exists(self.imp.p(*canali.FILE_RICORDATI)))

    def test_un_file_dei_ricordati_rovinato_non_ferma_la_console(self):
        lib.scrivi_json(self.imp.p(*canali.FILE_RICORDATI), {"copie": {"canali": {"canali": "Squadra;; rm"}}, "x": 3})
        self.assertNotIn("risposta", self.campo("canali"))                 # scritto male: non si ripropone
        with open(self.imp.p(*canali.FILE_RICORDATI), "w") as f:
            f.write("{ rotto")
        self.assertNotIn("risposta", self.campo("canali"))
        self.assertEqual(self.premi("canali", "Squadra")["codice"], 0)
        self.assertEqual(self.campo("canali")["risposta"], "Squadra")


class LaPagina(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.pagina = f.read()

    def test_i_canali_si_scelgono_da_un_elenco_e_si_possono_ancora_scrivere(self):
        self.assertIn('c.tipo==="canali"&&canaliNoti.length', self.pagina)
        self.assertIn('v.type="checkbox";v.value=n;v.checked=haPrima(n)', self.pagina)
        self.assertIn("Un canale che non è nell'elenco (facoltativo)", self.pagina)
        self.assertIn("selezionarne almeno uno", self.pagina)
        # senza elenco il campo resta quello di sempre: una riga da scrivere
        self.assertIn('c.tipo==="riga"||c.tipo==="canali"', self.pagina)

    @unittest.skipUnless(shutil.which("node"), "node non c'e': prova saltata")
    def test_la_scelta_diventa_la_riga_che_la_console_si_aspetta(self):
        """Il pezzo della pagina che mette insieme caselle e canale scritto a mano, provato da solo con node."""
        inizio = self.pagina.index("    for(const x of scelti){")
        fine = self.pagina.index("    for(const x of certificati){", inizio)
        programma = """
const campi={}, scritti=new Map(); let detto=null;
const sbaglia=(t)=>{detto=t;};
function prova(segnati, mano){
  detto=null; delete campi.canali;
  const scelti=[{c:{id:"canali",nome:"Canali"},caselle:segnati.map(([v,si])=>({value:v,checked:si})),altri:{id:"x",value:mano}}];
  (function(){%s})();
  return detto||campi.canali;
}
console.log(JSON.stringify([
  prova([["Squadra",true],["PROVA Squadra",false],["Direzione",true]], ""),
  prova([["Squadra",true]], "  Nuovo   Gruppo , squadra,Altro "),
  prova([["Squadra",false]], ""),
  prova(Array.from({length:11},(_,i)=>["C"+i,true]), ""),
]));
""" % self.pagina[inizio:fine]
        r = subprocess.run(["node", "-e", programma], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        uno, due, nessuno, troppi = json.loads(r.stdout)
        self.assertEqual(uno, "Squadra, Direzione")
        self.assertEqual(due, "Squadra, Nuovo Gruppo, Altro")              # lo stesso canale scritto due volte e' uno
        self.assertEqual(nessuno, "Canali: selezionarne almeno uno.")
        self.assertEqual(troppi, "Canali: al massimo dieci.")
        for riga in (uno, due):
            self.assertEqual(c.difetto_del_campo("canali", riga), "")


if __name__ == "__main__":
    unittest.main()
