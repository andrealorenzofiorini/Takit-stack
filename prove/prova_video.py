"""Il modulo Video dei droni (MediaMTX): la scheda, le impostazioni, i percorsi sotto ICARO (formato 20) e i pulsanti.

I pulsanti girano davvero (bash) con Docker finto e un server finto al posto di MediaMTX e dell'Hub. Le stesse cose sono
state provate a mano con MediaMTX 1.22.1 e Caddy 2.11.9 veri e un Hub simulato (29/12/2026): trasmissione in RTMP e RTSP,
lettura da fuori rifiutata, HLS e WebRTC da un browser con e senza il login.
"""
import copy
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
MODULO = os.path.join(RADICE, "moduli", "video")
sys.path[:0] = [QUI, os.path.join(RADICE, "strumenti"), os.path.join(MODULO, "servizi")]

import controlla  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import video  # noqa: E402

DOCKER = """#!/usr/bin/env bash
echo "$*" >> "$REGISTRO_DOCKER"
case "$1" in
  inspect) echo "${ACCESO:-true}" ;;
  pull) exit "${SCARICO:-0}" ;;
  run) echo "ERR: json: unknown field"; exit "${CODICE:-124}" ;;
esac
"""
MISURE = ('paths{name="live/drone1",state="ready"} 1\npaths{name="live/drone2",state="notReady"} 1\n'
          'paths_readers{name="live/drone2",state="ready"} 1\n')


def leggi(*pezzi):
    with open(os.path.join(*pezzi), encoding="utf-8") as f:
        return f.read()


class Percorsi(unittest.TestCase):
    """Formato 20: i video sotto l'indirizzo di ICARO, solo dopo il suo permesso."""

    def setUp(self):
        base = finto.cartella_temporanea(self)
        file = os.path.join(base, "impianto.json")
        with open(file, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.org"}, f)
        self.imp = lib.leggi_impianto(file)
        self.s = lib.carica_stack(self.imp)

    def icaro(self, solo):
        return motore.caddyfile(self.s, self.imp, solo)[0].split("icaro.esempio.org {\n")[1].split("\n}\n")[0]

    def test_ogni_video_passa_dal_permesso_e_senza_cookie(self):
        testo = self.icaro({"ingresso", "hub-icaro", "video"})
        for pezzo, porta in (("hls", video.HLS), ("webrtc", video.WEBRTC)):
            nome = "video_" + pezzo
            self.assertIn(f"\thandle /video/{pezzo}/* {{\n\t\t@{nome} path_regexp {nome} ^/video/{pezzo}/{motore.UN_FLUSSO}/{motore.UN_FILE}$\n"
                          f"\t\thandle @{nome} {{\n\t\t\trewrite * /{{re.{nome}.1}}/{{re.{nome}.2}}\n"
                          f"\t\t\tforward_auth 127.0.0.1:19540 {{\n\t\t\t\turi {video.PERMESSO}?flusso={{re.{nome}.1}}\n\t\t\t}}\n"
                          f"\t\t\treverse_proxy 127.0.0.1:{porta} {{\n\t\t\t\theader_up -Cookie\n\t\t\t\theader_up -Authorization\n"
                          f"\t\t\t\theader_down Location ^/ /video/{pezzo}/\n\t\t\t}}\n\t\t}}\n\t\thandle {{\n\t\t\trespond 404\n\t\t}}\n\t}}", testo)
        self.assertTrue(testo.endswith("\treverse_proxy 127.0.0.1:19540"))

    def test_il_flusso_si_ricava_come_vuole_icaro(self):
        """La tabella del gestore di ICARO (29/12/2026), e gli indirizzi che non devono passare."""
        forma = re.compile("^/" + motore.UN_FLUSSO + "/" + motore.UN_FILE + "$")
        for resto in ("index.m3u8", "main_stream.m3u8", "a1b2_video1_seg7.mp4", "whep", "whep/0a1b-2c3d"):
            self.assertEqual(forma.match("/live/drone1/" + resto).groups(), ("live/drone1", resto))
        for storto in ("/live/drone1", "/live/drone1/", "/live/../drone2/whep", "/live/drone1/../drone2/whep", "/live/drone1/whep/a/b",
                       "/live/drone1/..", "/live/drone1/%2e%2e/x", "/live/a&b/whep", "//drone1/whep"):
            self.assertIsNone(forma.match(storto), storto)

    def test_senza_il_modulo_video_icaro_resta_com_era(self):
        self.assertEqual(self.icaro({"ingresso", "hub-icaro"}), "\treverse_proxy 127.0.0.1:19540")

    def test_le_voci_sbagliate_si_dicono(self):
        giusta = self.s.moduli["hub-icaro"]

        def errori(cambia):
            m = copy.deepcopy(giusta)
            cambia(m, m["indirizzi"][0])
            return controlla.controlla_formato_3("x", m, None)
        self.assertEqual(errori(lambda m, i: None), [])
        for cambia in (lambda m, i: m.update(formato=19), lambda m, i: i.update(accesso="login"), lambda m, i: i.update(percorsi=[]),
                       lambda m, i: i["percorsi"][0].update(percorso="/*"), lambda m, i: i["percorsi"][0].update(percorso="/video/*"),
                       lambda m, i: i["percorsi"][0].update(percorso="/a b/*"), lambda m, i: i["percorsi"][0].update(modulo="hub-icaro"),
                       lambda m, i: i["percorsi"][0].update(porta=80), lambda m, i: i["percorsi"][0].update(permesso="/"),
                       lambda m, i: i["percorsi"][0].update(permesso="/a?b=c"), lambda m, i: i["percorsi"][0].update(argomento="a=b&c"),
                       lambda m, i: i["percorsi"][0].pop("permesso"), lambda m, i: i["percorsi"][0].update(altro=1)):
            self.assertEqual(len(errori(cambia)), 1)

    def test_un_modulo_che_non_esiste_si_dice(self):
        moduli = copy.deepcopy(self.s.moduli)
        moduli["hub-icaro"]["indirizzi"][0]["percorsi"][0]["modulo"] = "assente"
        errori = controlla.controlla_chiusura("p", list(moduli), ["smtp-esterno", "archivio-s3"], moduli, self.s.interfacce)
        self.assertIn("p: 'hub-icaro' affida un percorso a 'assente', che non esiste", errori)


class Impostazioni(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(video.impostazioni({"drone1": video.impronta("una")}, "p" * 40, ["192.0.2.1"]))

    def test_si_trasmette_solo_nel_proprio_flusso_e_si_legge_solo_da_questo_server(self):
        utenti = {u["user"]: u for u in self.d["authInternalUsers"]}
        self.assertEqual(utenti["drone1"]["permissions"], [{"action": "publish", "path": "live/drone1"}])
        self.assertEqual(utenti["any"]["ips"], ["127.0.0.1", "::1"])
        self.assertEqual([p["action"] for p in utenti["any"]["permissions"]], ["read", "metrics"])      # mai "publish"
        self.assertEqual(sorted(utenti), ["any", "drone1", "prova"])
        self.assertEqual(sorted(self.d["paths"]), ["live/drone1", "live/prova"])                        # niente flussi inventati

    def test_da_fuori_solo_le_porte_dichiarate(self):
        aperte = {self.d[k] for k in self.d if k.endswith("Address") and self.d[k].startswith(":")}
        scheda = json.loads(leggi(MODULO, "modulo.json"))
        self.assertEqual(aperte, {f":{i['valore']}" for i in scheda["indirizzi"]})
        for spento in ("api", "srt", "moq", "playback", "pprof"):
            self.assertIs(self.d[spento], False)
        self.assertNotIn("record", json.dumps(self.d))

    def test_il_contenitore_non_ha_privilegi(self):
        testo = leggi(MODULO, "servizi", "compose.yaml")
        for riga in ('    user: "10001:10001"\n', "    read_only: true\n", "      - ALL\n", "      - no-new-privileges:true\n",
                     "    mem_limit: 1g\n", "    network_mode: host\n", "/video/impostazioni:/impostazioni:ro\n"):
            self.assertIn(riga, testo)
        self.assertNotIn("ports:", testo)


class Pulsanti(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.p = lambda *x: os.path.join(self.base, *x)
        os.makedirs(self.p("dati"))
        with open(self.p("docker"), "w") as f:
            f.write(DOCKER)
        os.chmod(self.p("docker"), 0o755)
        with open(self.p("segreti"), "w") as f:
            f.write("ALTRO=x\nVIDEO_PROVA_PASSWORD=" + "p" * 48 + "\n")
        self.codice_hub = 401
        prova = self

        class Risponde(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                misure = self.path == "/metrics"
                self.send_response(200 if misure else prova.codice_hub)
                self.end_headers()
                if misure:
                    self.wfile.write(MISURE.encode())

            def log_message(self, *_):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Risponde)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        porta = str(self.server.server_address[1])
        # una copia del modulo, con la porta delle misure del server finto
        shutil.copytree(MODULO, self.p("video"), ignore=shutil.ignore_patterns("__pycache__"))
        programma = leggi(MODULO, "servizi", "video.py").replace("19601, 19602", "19601, " + porta)
        with open(self.p("video", "servizi", "video.py"), "w", encoding="utf-8") as f:
            f.write(programma)
        self.ambiente = {"PATH": os.environ["PATH"], "LC_ALL": "C.UTF-8", "TAKIT_DATI": self.p("dati"), "TAKIT_SEGRETI": self.p("segreti"),
                         "TAKIT_DOMINIO": "esempio.invalid", "TAKIT_DOCKER": self.p("docker"), "REGISTRO_DOCKER": self.p("docker.log"),
                         "TAKIT_PORTA_HUB_ICARO": porta, "TAKIT_ATTESA_VIDEO": "1", "TAKIT_CONSEGNA": self.p("foglio"),
                         "TAKIT_CONSEGNA_NOME": self.p("nome")}

    def lancia(self, file, ingresso="", **in_piu):
        r = subprocess.run(["bash", self.p("video", file)], input=ingresso, capture_output=True, text=True,
                           env=dict(self.ambiente, **in_piu))
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout

    def impostazioni(self):
        return json.loads(leggi(self.p("dati", "video", "impostazioni", "mediamtx.yml")))

    def prepara(self):
        self.assertEqual(self.lancia("servizi/prepara.sh")[0], 0)

    def test_se_icaro_risponde_a_chiunque_non_si_installa(self):
        self.codice_hub = 200
        codice, testo = self.lancia("servizi/prepara.sh")
        self.assertEqual(codice, 1)
        self.assertIn("i video sarebbero visibili a chiunque", testo)
        self.assertFalse(os.path.exists(self.p("dati", "video")))
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 1)
        self.assertEqual(self.lancia("azioni/controlla.sh")[0], 1)

    def test_senza_pannello_droni_si_installa_e_lo_dice(self):
        self.codice_hub = 404
        codice, testo = self.lancia("servizi/prepara.sh")
        self.assertEqual(codice, 0)
        self.assertIn("non ha ancora il pannello DRONI", testo)
        self.assertEqual(self.lancia("servizi/guardia.sh")[0], 0)              # non e' un guasto dei video

    def test_un_drone_nuovo_e_la_password_solo_nel_foglio(self):
        self.prepara()
        codice, testo = self.lancia("azioni/aggiungi.sh", "Drone1\n")
        self.assertEqual(codice, 0, testo)
        foglio = leggi(self.p("foglio"))
        password = foglio.split("&pass=")[1].split("\n")[0]
        self.assertRegex(password, r"^[A-Za-z0-9]{24}$")
        self.assertIn(f"\nrtmp://takserver.esempio.invalid:1935/live/drone1?user=drone1&pass={password}\n", foglio)
        self.assertIn(f"\nrtsp://drone1:{password}@takserver.esempio.invalid:8554/live/drone1\n", foglio)
        self.assertEqual(leggi(self.p("nome")), "video-drone-drone1.txt\n")
        self.assertNotIn(password, testo)
        for cartella, _, file in os.walk(self.p("dati")):
            for f in file:
                self.assertNotIn(password, leggi(cartella, f))
                self.assertEqual(stat.S_IMODE(os.stat(os.path.join(cartella, f)).st_mode) & 0o077, 0)
        self.assertEqual(self.impostazioni()["authInternalUsers"][0]["pass"], "sha256:" + video.impronta(password))
        self.lancia("azioni/aggiungi.sh", "drone1\n")                         # di nuovo: password nuova, un drone solo
        self.assertNotIn(password, leggi(self.p("foglio")))
        self.assertEqual(len(self.impostazioni()["authInternalUsers"]), 3)
        self.prepara()                                                         # reinstallare non toglie i droni
        self.assertIn("live/drone1", self.impostazioni()["paths"])

    def test_nomi_che_non_vanno(self):
        self.prepara()
        for nome in ("", "abc", "prova", "PROVA", "-drone", "drone 1", "live/x1", "a" * 41):
            codice, testo = self.lancia("azioni/aggiungi.sh", nome + "\n")
            self.assertEqual(codice, 1, nome)
            self.assertIn("ERRORE: Impossibile creare l'indirizzo: ", testo)
        self.assertFalse(os.path.exists(self.p("foglio")))

    def test_un_elenco_rovinato_non_si_riscrive(self):
        self.prepara()
        with open(self.p("dati", "video", "droni", "droni.json"), "w") as f:
            f.write("{")
        codice, testo = self.lancia("azioni/aggiungi.sh", "drone1\n")
        self.assertEqual(codice, 1)
        self.assertIn("ripristinarlo da un backup", testo)
        self.assertEqual(leggi(self.p("dati", "video", "droni", "droni.json")), "{")

    def test_rimuovere_riavvia_per_scollegare_chi_trasmette(self):
        self.prepara()
        self.lancia("azioni/aggiungi.sh", "drone1\n")
        self.assertIn("Nessuna modifica", self.lancia("azioni/rimuovi.sh", "drone9\n")[1])
        self.assertNotIn("restart", leggi(self.p("docker.log")))
        self.assertEqual(self.lancia("azioni/rimuovi.sh", "drone1\n")[0], 0)
        self.assertIn("restart takit-video-1", leggi(self.p("docker.log")))
        self.assertNotIn("live/drone1", self.impostazioni()["paths"])

    def test_controlla_dice_chi_trasmette(self):
        self.prepara()
        for n in ("drone1", "drone2"):
            self.lancia("azioni/aggiungi.sh", n + "\n")
        codice, testo = self.lancia("azioni/controlla.sh")
        self.assertEqual(codice, 0)
        self.assertIn("✔ live/drone1: sta trasmettendo\n  - live/drone2: non trasmette\n", testo)
        self.assertIn("In trasmissione ora: 1.", testo)
        self.assertEqual(self.lancia("azioni/controlla.sh", ACCESO="false")[0], 1)

    def test_versione_nuova(self):
        self.prepara()
        os.makedirs(self.p("prova"))
        base = {"TAKIT_VERSIONE_PROVATA": "1.22.1", "TAKIT_PROVA": self.p("prova"), "TAKIT_VERSIONE_DA_PROVARE": "1.23.0"}
        for in_piu, atteso in (({}, 0), ({"CODICE": "0"}, 0), ({"CODICE": "1"}, 1), ({"CODICE": "125"}, 3), ({"SCARICO": "1"}, 3),
                               ({"TAKIT_VERSIONE_DA_PROVARE": "2.0.0"}, 4)):
            self.assertEqual(self.lancia("prova/prova-versione.sh", **dict(base, **in_piu))[0], atteso, in_piu)

    def test_un_rinvio_al_login_tiene_chiuso(self):
        for codice, atteso in ((302, "CHIUSO"), (403, "CHIUSO"), (204, "APERTO"), (404, "MANCA"), (500, "SPENTO"), (0, "SPENTO")):
            with mock.patch.object(video, "chiedi", return_value=(codice, "")):
                self.assertEqual(video.permesso(), atteso)


if __name__ == "__main__":
    unittest.main()
