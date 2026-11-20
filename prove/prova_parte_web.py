"""La parte web del TAK Server (dalla alfa.30). Il 20/11/2026 in laboratorio, dopo "Aggiorna l'installazione", la parte web
del TAK Server non e' partita: "Accendi la federazione" (alfa.25) aveva tolto dal deposito delle autorita' della federazione
l'unica che c'era, e con il deposito vuoto il connettore 8444 non si accende ("the trustAnchors parameter must be
non-empty"). Le prove dello stack aprivano soltanto la porta, che Docker tiene aperta anche quando dentro nessuno ascolta,
e dicevano che rispondeva. Qui: la prova vera (servizi/risponde.py), il deposito che non resta mai vuoto (servizi/comune.sh),
la sorveglianza delle porte (salute.py) e il rimedio che aspetta anche la parte web (azioni/riparti.sh)."""
import datetime
import os
import socket
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import finto  # noqa: E402
import salute  # noqa: E402

TAK = os.path.join(RADICE, "moduli", "nucleo-tak")
RISPONDE = os.path.join(TAK, "servizi", "risponde.py")

DOCKER_FINTO = r"""#!/bin/bash
# un Docker finto: risponde come dicono i file della sua cartella
Q="$(dirname "$0")"
echo "$*" >> "$Q/chiamate"
case "$1" in
  image) exit 0 ;;
  inspect) case "$*" in *Running*) [ -f "$Q/acceso" ] && echo true || echo false ;;
                        *StartedAt*) cat "$Q/partito" 2>/dev/null ;;
                        *) [ -f "$Q/manca" ] && exit 1; cat "$Q/partito" 2>/dev/null ;; esac ;;
  run) case "$*" in
         *" deposito conta") cat "$Q/quante" 2>/dev/null ;;
         *" deposito metti "*) echo "${*: -1}" >> "$Q/messo" ;;
       esac ;;
  restart) echo restart >> "$Q/fatto" ;;
  logs) echo "riga del registro del contenitore" ;;
esac
"""


def ora_utc(minuti_fa: int, formato: str) -> str:
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minuti_fa)).strftime(formato)


def registro_fallito(minuti_fa: int, causa: str = "the trustAnchors parameter must be non-empty") -> str:
    """Le righe del registro della parte web quando la sua applicazione muore partendo, come in laboratorio."""
    quando = ora_utc(minuti_fa, "%Y-%m-%d-%H:%M:%S.123")
    return (f"{quando} [main] ERROR o.apache.catalina.util.LifecycleBase - Failed to start component [Connector[\"https-jsse-nio-8444\"]]\n"
            "org.apache.catalina.LifecycleException: Protocol handler start failed\n"
            "Caused by: java.lang.IllegalArgumentException: Error creating SSLContext\n"
            f"Caused by: java.security.InvalidAlgorithmParameterException: {causa}\n"
            f"{quando} [main] ERROR o.s.b.d.LoggingFailureAnalysisReporter - \n\n***************************\n"
            "APPLICATION FAILED TO START\n***************************\n\nDescription:\n\n"
            "The Tomcat connector configured to listen on port 8444 failed to start. The port may already be in use or the "
            "connector may be misconfigured.\n\nAction:\n\nVerify the connector's configuration.\n")


def risponde(*argomenti) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, RISPONDE, *map(str, argomenti)], capture_output=True, text=True, timeout=60)


def porta_chiusa() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


class LaProvaVera(unittest.TestCase):
    def test_tls_risponde_anche_chi_vuole_un_certificato_e_non_il_proxy_di_docker(self):
        self.assertEqual(risponde("tls", finto.server_tls(self)).returncode, 0)
        self.assertEqual(risponde("tls", finto.server_tls(self, vuole_un_certificato=True)).returncode, 0)
        self.assertEqual(risponde("tls", finto.server_tls(self, chiude_subito=True)).returncode, 1)
        self.assertEqual(risponde("tls", porta_chiusa()).returncode, 1)

    def test_tcp_conta_chi_tiene_il_collegamento(self):
        ascolto = socket.socket()
        self.addCleanup(ascolto.close)
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen(4)
        self.assertEqual(risponde("tcp", ascolto.getsockname()[1]).returncode, 0)     # aspetta che parliamo noi
        self.assertEqual(risponde("tcp", finto.server_tls(self)).returncode, 0)
        self.assertEqual(risponde("tcp", finto.server_tls(self, chiude_subito=True)).returncode, 1)
        self.assertEqual(risponde("tcp", porta_chiusa()).returncode, 1)

    def test_il_registro_dice_perche_ma_solo_se_e_di_questa_partenza(self):
        base = finto.cartella_temporanea(self)
        registro = os.path.join(base, "takserver-api.log")
        with open(registro, "w") as f:
            f.write("2026-11-20-18:24:56.783 [main] WARN qualcosa\n" + registro_fallito(10))
        chiusa = finto.server_tls(self, chiude_subito=True)
        r = risponde("tls", chiusa, registro, ora_utc(20, "%Y-%m-%dT%H:%M:%S.615798529Z"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("il deposito delle autorità della federazione (fed-truststore.jks) è vuoto", r.stdout)
        # il contenitore e' ripartito dopo: quel cartello e' di prima, si aspetta ancora
        self.assertEqual(risponde("tls", chiusa, registro, ora_utc(5, "%Y-%m-%dT%H:%M:%SZ")).returncode, 1)
        # un guasto che non si conosce: si dice la descrizione del registro
        with open(registro, "w") as f:
            f.write(registro_fallito(1, causa="qualcos'altro"))
        r = risponde("tls", chiusa, registro, ora_utc(20, "%Y-%m-%dT%H:%M:%SZ"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("la parte web non è partita (The Tomcat connector configured to listen on port 8444", r.stdout)
        # senza registro, o senza ora del contenitore, non si dice niente di piu'
        self.assertEqual(risponde("tls", chiusa, os.path.join(base, "non-c-e.log"), ora_utc(20, "%Y-%m-%dT%H:%M:%SZ")).returncode, 1)
        self.assertEqual(risponde("tls", chiusa, registro, "").returncode, 1)
        self.assertEqual(risponde("niente").returncode, 1)

    def test_la_sorveglianza_non_si_fa_ingannare_dal_proxy_di_docker(self):
        ascolto = socket.socket()
        self.addCleanup(ascolto.close)
        ascolto.bind(("127.0.0.1", 0))
        ascolto.listen(4)
        self.assertEqual(salute.porta_con_qualcuno(ascolto.getsockname()[1]), "")
        chiusa = finto.server_tls(self, chiude_subito=True)
        self.assertEqual(salute.porta_con_qualcuno(chiusa),
                         f"la porta {chiusa} si apre, ma il collegamento si chiude subito: dentro non ascolta nessuno")
        p = porta_chiusa()
        self.assertEqual(salute.porta_con_qualcuno(p), f"la porta {p} non accetta collegamenti")


class Banco(unittest.TestCase):
    def setUp(self):
        self.base = finto.cartella_temporanea(self)
        self.finti = os.path.join(self.base, "finti")
        os.makedirs(self.finti)
        self.docker = os.path.join(self.finti, "docker")
        with open(self.docker, "w") as f:
            f.write(DOCKER_FINTO)
        os.chmod(self.docker, 0o755)
        self.dati = os.path.join(self.base, "dati")
        self.files = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "certs", "files")
        self.registri = os.path.join(self.dati, "nucleo-tak", "pacchetto-aperto", "tak", "logs")
        os.makedirs(self.files)
        os.makedirs(self.registri)
        self.segreti = os.path.join(self.base, "segreti.env")
        with open(self.segreti, "w") as f:
            f.write("TAK_DB_PASSWORD=database-di-prova\nTAK_CERT_PASSWORD=certificati-di-prova\n")

    def metti(self, nome, testo=""):
        with open(os.path.join(self.finti, nome), "w") as f:
            f.write(testo)

    def finto(self, nome):
        try:
            with open(os.path.join(self.finti, nome)) as f:
                return f.read()
        except OSError:
            return None

    def comune(self, comando, **ambiente):
        """Un pezzo di servizi/comune.sh, con il Docker finto."""
        e = dict(os.environ, TAKIT_DATI=self.dati, TAKIT_SEGRETI=self.segreti, TAKIT_DOMINIO="prova.esempio.org",
                 TAKIT_DOCKER=self.docker, **ambiente)
        return subprocess.run(["bash", "-c", f'source "{TAK}/servizi/comune.sh"; {comando}'], env=e,
                              capture_output=True, text=True, timeout=120)


class DepositoDellaFederazione(Banco):
    def test_vuoto_ci_va_il_segnaposto_e_il_server_riparte(self):
        self.metti("quante", "0\n")
        self.metti("acceso")
        with open(os.path.join(self.files, "fed-truststore.jks"), "wb") as f:
            f.write(b"deposito vuoto")
        r = self.comune("federazione_mai_vuota")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("il deposito delle autorità della federazione era vuoto", r.stdout)
        self.assertEqual(self.finto("messo"), "takit-segnaposto-federazione\n")
        self.assertTrue(os.path.exists(os.path.join(self.dati, "nucleo-tak", "da-riavviare")))
        pem = os.path.join(self.files, "takit-segnaposto-federazione.pem")
        testo = subprocess.run(["openssl", "x509", "-in", pem, "-noout", "-text"], capture_output=True, text=True).stdout
        self.assertIn("CA:TRUE", testo)
        self.assertIn("takit-segnaposto-federazione", testo)
        # la chiave non resta da nessuna parte: con il segnaposto non entra nessuno
        self.assertFalse([x for x in os.listdir(self.files) if x != "fed-truststore.jks" and not x.endswith(".pem")])
        # la password arriva dall'ambiente, mai sulla riga di comando
        self.assertNotIn("certificati-di-prova", self.finto("chiamate"))
        # rifatto: il segnaposto c'e' gia', si rimette solo se il deposito e' di nuovo vuoto
        prima = os.stat(pem).st_mtime_ns
        self.comune("federazione_mai_vuota")
        self.assertEqual(os.stat(pem).st_mtime_ns, prima)

    def test_con_le_sue_autorita_non_si_tocca_e_non_si_nomina(self):
        self.metti("quante", "2\n")
        with open(os.path.join(self.files, "fed-truststore.jks"), "wb") as f:
            f.write(b"deposito")
        r = self.comune("federazione_mai_vuota")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIsNone(self.finto("messo"))

    def test_senza_deposito_o_se_non_si_legge(self):
        r = self.comune("federazione_mai_vuota")
        self.assertEqual((r.returncode, r.stdout), (0, ""))         # lo crea makeRootCa.sh: non lo si inventa
        with open(os.path.join(self.files, "fed-truststore.jks"), "wb") as f:
            f.write(b"deposito")
        r = self.comune("federazione_mai_vuota")                    # keytool non dice quante sono
        self.assertEqual(r.returncode, 0)
        self.assertIn("Non riesco a contare le autorità", r.stdout)
        self.assertIsNone(self.finto("messo"))


class AspettaIlServer(Banco):
    def test_risponde_solo_se_comincia_il_collegamento_cifrato(self):
        self.metti("acceso")
        r = self.comune("aspetta_il_server && echo pronto", TAKIT_PORTA_DEL_SERVER=str(finto.server_tls(self)))
        self.assertEqual(r.stdout.strip(), "pronto", r.stderr)

    def test_la_parte_web_morta_partendo_si_dice_subito_con_il_motivo(self):
        self.metti("acceso")
        self.metti("partito", ora_utc(5, "%Y-%m-%dT%H:%M:%S.615798529Z"))
        with open(os.path.join(self.registri, "takserver-api.log"), "w") as f:
            f.write(registro_fallito(2))
        r = self.comune("aspetta_il_server", TAKIT_PORTA_DEL_SERVER=str(finto.server_tls(self, chiude_subito=True)),
                        TAKIT_GIRI_ATTESA_SERVER="30", TAKIT_PAUSA_ATTESA_SERVER="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: la parte web del TAK Server (porte 8443 e 8446", r.stdout)
        self.assertIn("il deposito delle autorità della federazione (fed-truststore.jks) è vuoto", r.stdout)
        self.assertIn("I telefoni già collegati (porta 8089) continuano a funzionare", r.stdout)
        self.assertEqual(self.finto("chiamate").count("logs"), 0)      # il motivo c'e': non serve il registro del contenitore

    def test_senza_motivo_dopo_i_giri_dice_le_ultime_righe(self):
        self.metti("acceso")
        r = self.comune("aspetta_il_server", TAKIT_PORTA_DEL_SERVER=str(finto.server_tls(self, chiude_subito=True)),
                        TAKIT_GIRI_ATTESA_SERVER="2", TAKIT_PAUSA_ATTESA_SERVER="0")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERRORE: il TAK Server non risponde sulla porta 8443", r.stdout)
        self.assertIn("riga del registro del contenitore", r.stdout)


class Riparti(Banco):
    def riparti(self, **ambiente):
        e = dict(os.environ, TAKIT_DATI=self.dati, TAKIT_DOCKER=self.docker, **ambiente)
        return subprocess.run(["bash", os.path.join(TAK, "azioni", "riparti.sh")], env=e, capture_output=True, text=True,
                              timeout=120)

    def test_aspetta_la_porta_dei_telefoni_e_la_parte_web(self):
        self.metti("partito", ora_utc(1, "%Y-%m-%dT%H:%M:%SZ"))
        r = self.riparti(TAKIT_PORTA_DISPOSITIVI=str(finto.server_tls(self)), TAKIT_PORTA_DEL_SERVER=str(finto.server_tls(self)))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("✔ TAK Server ripartito: la porta 8089 e la parte web rispondono", r.stdout)
        self.assertEqual(self.finto("fatto"), "restart\n")

    def test_la_porta_dei_telefoni_si_ma_la_parte_web_no(self):
        self.metti("partito", ora_utc(5, "%Y-%m-%dT%H:%M:%SZ"))
        with open(os.path.join(self.registri, "takserver-api.log"), "w") as f:
            f.write(registro_fallito(2))
        r = self.riparti(TAKIT_PORTA_DISPOSITIVI=str(finto.server_tls(self)),
                         TAKIT_PORTA_DEL_SERVER=str(finto.server_tls(self, chiude_subito=True)), TAKIT_ATTESA_RIPARTENZA="60")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("la porta 8089 risponde (i telefoni rientrano), ma la parte web no", r.stdout)
        self.assertIn("fed-truststore.jks", r.stdout)

    def test_il_proxy_di_docker_non_basta_per_la_porta_dei_telefoni(self):
        self.metti("partito", ora_utc(1, "%Y-%m-%dT%H:%M:%SZ"))
        r = self.riparti(TAKIT_PORTA_DISPOSITIVI=str(finto.server_tls(self, chiude_subito=True)), TAKIT_ATTESA_RIPARTENZA="5")
        self.assertEqual(r.returncode, 1)
        self.assertIn("la porta 8089 non risponde ancora", r.stdout)


class Portale(unittest.TestCase):
    def test_con_la_porta_chiusa_non_manda_a_rifare_il_nome(self):
        with open(os.path.join(RADICE, "moduli", "portale", "servizi", "comune.sh"), encoding="utf-8") as f:
            t = f.read()
        caso = t.split("*ECONNREFUSED*|*ECONNRESET*)", 1)[1].split(";;", 1)[0]
        self.assertIn("La parte web del TAK Server (porta 8443) non è accesa", caso)
        self.assertNotIn("deve prendere il nome", caso)


if __name__ == "__main__":
    unittest.main()
