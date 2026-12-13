"""Prove del rapporto per l'assistenza (pulsante della console): con un Docker finto che lascia scappare dei
segreti nei registri, e su un server dove non risponde niente."""
import json
import os
import stat
import subprocess
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402

RAPPORTO = os.path.join(RADICE, "moduli", "sistema", "azioni", "rapporto.sh")
FILI = ('@@@ PROCESSO 42 spring.profiles.active=api\\nFull thread dump OpenJDK\\n\\n"http-nio-8443-exec-7" #91 daemon\\n'
        '   java.lang.Thread.State: RUNNABLE\\n\\tat java.naming/com.sun.jndi.ldap.Connection.readReply(Connection.java:444)\\n\\n'
        '"http-nio-8443-exec-1" #80 daemon\\n   java.lang.Thread.State: WAITING (parking)\\n'
        '\\tat org.apache.tomcat.util.threads.TaskQueue.take(TaskQueue.java:117)\\n\\n"main" #1\\n   java.lang.Thread.State: WAITING\\n\\tat x.y(Z.java)\\n')


class Rapporto(unittest.TestCase):
    def setUp(self):
        base = finto.cartella_temporanea(self)
        self.base = base
        self.segreti, self.consegna = os.path.join(base, "segreti.env"), os.path.join(base, "consegna", "rapporto.txt")
        os.makedirs(os.path.dirname(self.consegna))
        with open(self.segreti, "w") as f:
            f.write("TAK_CERT_PASSWORD=segreto-dei-certificati\nIDENTITA_TOKEN_GESTIONE=chiave-del-login\nCORTO=abc\n")
        self.docker = os.path.join(base, "docker")
        tak = os.path.join(base, "dati", "nucleo-tak", "pacchetto-aperto", "tak")
        os.makedirs(os.path.join(tak, "logs"))
        with open(os.path.join(tak, "CoreConfig.xml"), "w") as f:
            f.write('<Configuration>\n<auth default="ldap">\n<ldap url="ldap://takit-elenco:3389" serviceAccountCredential="un-segreto-non-in-elenco"/>\n'
                    '</auth>\n</Configuration>\n')
        self.schema = os.path.join(tak, "CoreConfig.xsd")
        with open(self.schema, "w") as f:
            f.write('<xs:schema>\n<xs:element name="ldap">\n<xs:attribute name="url" type="xs:string"/>\n'
                    '<xs:attribute name="updateinterval" type="xs:int" use="optional">\n<xs:annotation>\n'
                    '<xs:documentation>Frequenza di prova, scritta nello schema finto</xs:documentation>\n</xs:annotation>\n'
                    '</xs:attribute>\n</xs:element>\n</xs:schema>\n')
        with open(os.path.join(tak, "logs", "takserver-api.log"), "w") as f:
            f.write("riga normale\nERROR exception connecting to LDAP con segreto-dei-certificati\n")

    def scrivi_docker(self, rotto=False):
        with open(self.docker, "w") as f:
            f.write("#!/bin/bash\nexit 1\n" if rotto else f"""#!/bin/bash
case "$1" in
  ps) if [ "$2" = "-aq" ]; then echo abc123; else echo "takit-nucleo-tak-server-1 Up 2 hours"; fi ;;
  inspect) echo "/takit-nucleo-tak-server-1 riavvii=3 fermato-per-memoria=true indirizzo=172.18.0.4" ;;
  stats) echo "takit-nucleo-tak-server-1 3% 3.1GiB / 7.6GiB" ;;
  logs) echo "registro: chiave-del-login"; echo 'password="pippo-123456" Authorization: Bearer abcdefghij0123456789'
        echo 'db_pass=zucca-987654 PASSWORDS: rapa-987654 passcode: cece-987654 keystorePass="fava-987654" PGPASSWORD=orzo-987654' ;;
  exec) case "$*" in
          *Thread.print*) printf '{FILI}' ;;
          *node*) cat > /dev/null; echo "1. come la prova dei collegamenti: 0.0s porta aperta; 25.0s nessuna risposta, mi fermo" ;;
          *) echo "processo 42: spring.profiles.active=api" ;;
        esac ;;
esac
exit 0
""")
        os.chmod(self.docker, 0o755)

    def lancia(self, acceso_da="86400"):
        # due operazioni gia' fatte dalla console: una riuscita di una persona, una fallita premuta dallo stack
        esiti = os.path.join(self.base, "lavoro", "pubblico", "esiti")
        os.makedirs(esiti, exist_ok=True)
        impianto = os.path.join(self.base, "impianto.json")
        with open(impianto, "w") as f:
            json.dump({"lavoro": os.path.join(self.base, "lavoro"), "dati": os.path.join(self.base, "dati")}, f)
        # un modulo installato un'ora fa, uno un mese fa: nel "che cosa e' cambiato" va solo il primo
        import time
        with open(os.path.join(self.base, "lavoro", "installati.json"), "w") as f:
            json.dump({"nucleo-tak": {"quando": int(time.time()) - 3600, "acceso": True},
                       "identita": {"quando": int(time.time()) - 30 * 86400, "acceso": True}}, f)
        for nome, e in (("000000000000001-aa.json", {"nome": "identita: controlla-elenco", "utente": "andrea", "inizio": 1000, "fine": 1003, "codice": 0,
                                                     "uscita": "== Dettagli\nmolte righe\n== In breve\n✔ L'elenco di utenti e gruppi risponde: 6 utenti.\n"
                                                               "✔ Collaudo passato: 12 moduli rispondono.\n"}),
                        ("000000000000002-bb.json", {"nome": "identita: riavvia-elenco", "utente": "takit-di-guardia", "inizio": 2000, "fine": 2040, "codice": 1,
                                                     "uscita": "== In breve\nERRORE: l'elenco risponde, ma non accetta l'utente di servizio (segreto-dei-certificati).\n"})):
            with open(os.path.join(esiti, nome), "w") as f:
                json.dump(e, f)
        ambiente = {"PATH": os.environ["PATH"], "TAKIT_RADICE": RADICE, "TAKIT_DATI": os.path.join(self.base, "dati"), "TAKIT_IMPIANTO": impianto,
                    "TAKIT_SEGRETI": self.segreti, "TAKIT_DOCKER": self.docker, "TAKIT_DOMINIO": "prova.esempio.org",
                    "TAKIT_CONSEGNA": self.consegna, "TAKIT_RAPPORTO_ATTESA": "0", "TAKIT_ACCESO_DA": acceso_da}
        return subprocess.run(["bash", RAPPORTO], capture_output=True, text=True, env=ambiente)

    def rapporto(self):
        with open(self.consegna, encoding="utf-8") as f:
            return f.read()

    def test_un_rapporto_fatto_appena_dopo_un_riavvio_lo_dice(self):
        """(10/12/2026) Un rapporto preso un minuto dopo un riavvio: carico 10 e TAK Server "CHIUSO" perche' stava ancora
        partendo. Niente di rotto, ma e' servito un secondo rapporto per saperlo. Sotto i dieci minuti lo si dice."""
        self.scrivi_docker()
        r = self.lancia(acceso_da="75")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        frase = "Il server e' acceso da 1 minuti: carico, memoria e risposte dei moduli sono ancora quelli dell'avvio"
        self.assertIn("! " + frase, r.stdout)
        self.assertIn("rifai il rapporto quando e' acceso da almeno dieci minuti", r.stdout)
        testo = self.rapporto()
        self.assertIn("--- ATTENZIONE: server appena partito\n" + frase, testo)
        self.assertLess(testo.index("server appena partito"), testo.index("======== Memoria e disco"))
        # a dieci minuti non piu'; un valore che non e' un numero non ferma il rapporto
        for da in ("600", "boh"):
            r = self.lancia(acceso_da=da)
            self.assertEqual(r.returncode, 0, da)
            self.assertNotIn("ATTENZIONE: server appena partito", self.rapporto())

    def test_raccoglie_tutto_in_un_file_senza_segreti(self):
        self.scrivi_docker()
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ Rapporto pronto", r.stdout)
        # (10/12/2026) il rapporto va a chi cura lo stack, chiunque sia: non "alla conversazione"
        self.assertRegex(r.stdout, r"✔ Rapporto pronto \(\d+ righe\): scaricarlo e inviarlo ai manutentori dello stack\.")
        self.assertNotIn("conversazione", r.stdout)
        # si cerca la riga dell'avviso, non due parole: il rapporto riporta anche il titolo dell'ultima modifica dello
        # stack, e una modifica che si chiamava "...il server e' appena partito" faceva fallire questa prova
        self.assertNotIn("ATTENZIONE: server appena partito", self.rapporto())
        self.assertNotIn("Il server e' acceso da", r.stdout)
        self.assertEqual(stat.S_IMODE(os.stat(self.consegna).st_mode), 0o600)
        testo = self.rapporto()
        # le ultime operazioni della console, dalla piu' recente, con chi le ha premute e com'e' finita
        self.assertRegex(testo, r"FALLITA  identita: riavvia-elenco  \(lo stack, per ripristino, 40 secondi\)\n      ERRORE: l'elenco risponde, ma non accetta")
        self.assertRegex(testo, r"riuscita  identita: controlla-elenco  \(andrea, 3 secondi\)\n      ✔ L'elenco di utenti e gruppi risponde: 6 utenti\.")
        self.assertLess(testo.index("identita: riavvia-elenco"), testo.index("identita: controlla-elenco"))
        self.assertNotIn("molte righe", testo)
        # che cosa e' cambiato sul server, dal piu' recente: moduli, file di impostazione (solo quando, mai il contenuto)
        cambiato = testo.split("--- che cosa e' cambiato sul server negli ultimi 7 giorni, dal piu' recente\n")[1].split("\n---")[0]
        self.assertIn("modulo nucleo-tak: installato o aggiornato", cambiato)
        self.assertNotIn("modulo identita", cambiato)
        self.assertIn("file cambiato: impostazione del TAK Server (CoreConfig.xml)", cambiato)
        self.assertIn("file cambiato: file dell’impianto", cambiato)
        self.assertNotIn("takit-elenco", cambiato)                       # il contenuto dei file non c'e'
        for titolo in ("Memoria e disco", "Contenitori", "Login (Authentik)", "TAK Server, chiamato da dentro il contenitore del portale",
                       "TAK Server: che cosa sta facendo", "Portale e ingresso"):
            self.assertIn("======== " + titolo, testo)
        self.assertIn("riavvii=3 fermato-per-memoria=true", testo)
        self.assertIn("1. come la prova dei collegamenti: 0.0s porta aperta; 25.0s nessuna risposta, mi fermo", testo)
        # dei fili del TAK Server restano quelli che dicono qualcosa: prima chi e' fermo sull'elenco del login
        self.assertIn("processo 42 spring.profiles.active=api: 3 fili", testo)
        self.assertLess(testo.index("com.sun.jndi.ldap.Connection.readReply"), testo.index("TaskQueue.take"))
        self.assertNotIn('"main"', testo)
        # nessun segreto: ne' quelli del file dei segreti, ne' cio' che somiglia a una password o a una chiave
        for segreto in ("segreto-dei-certificati", "chiave-del-login", "pippo-123456", "abcdefghij0123456789", "un-segreto-non-in-elenco",
                        "zucca-987654", "rapa-987654", "cece-987654", "fava-987654", "orzo-987654"):
            self.assertNotIn(segreto, testo + r.stdout + r.stderr)
        # ...ma una parola italiana che comincia per "pass" non e' una password (fino alla alfa.54: "passato: ••• moduli")
        self.assertIn("Collaudo passato: 12 moduli rispondono.", testo)
        self.assertIn("exception connecting to LDAP con •••", testo)
        self.assertIn('serviceAccountCredential=•••', testo)
        # (10/12/2026) che cosa dice il TAK Server di updateinterval: le righe del suo schema su quell'impostazione, e basta
        schema = testo.split("--- che cosa dice il TAK Server di updateinterval (dal suo schema, CoreConfig.xsd)\n")[1].split("\n---")[0]
        self.assertIn('4:<xs:attribute name="updateinterval" type="xs:int" use="optional">', schema)
        self.assertIn("Frequenza di prova, scritta nello schema finto", schema)
        self.assertNotIn('name="url"', schema)
        # uno schema che manca, o che non ne parla, si dice: il rapporto esce lo stesso
        os.remove(self.schema)
        self.assertEqual(self.lancia().returncode, 0)
        self.assertIn("schema non trovato (CoreConfig.xsd) accanto alla configurazione del TAK Server", self.rapporto())
        with open(self.schema, "w") as f:
            f.write("<xs:schema/>\n")
        self.assertEqual(self.lancia().returncode, 0)
        self.assertIn("nello schema non c e updateinterval", self.rapporto())
        # non resta niente in giro accanto al file consegnato
        self.assertEqual(os.listdir(os.path.dirname(self.consegna)), ["rapporto.txt"])

    def test_su_un_server_dove_non_risponde_niente_il_rapporto_esce_lo_stesso(self):
        self.scrivi_docker(rotto=True)
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        testo = self.rapporto()
        self.assertIn("(finito con codice 1", testo)
        self.assertIn("nessun elenco dei fili trovato", testo)
        self.assertIn("======== Portale e ingresso", testo)

    def test_un_aggiornamento_del_pacchetto_non_riuscito_porta_i_suoi_registri(self):
        nt = os.path.join(self.base, "dati", "nucleo-tak")
        tolto = os.path.join(nt, "pacchetto-tolto")
        os.makedirs(os.path.join(tolto, "tak", "logs"))
        os.makedirs(os.path.join(nt, "costruzione"))
        with open(os.path.join(tolto, ".pacchetto"), "w") as f:
            f.write("takserver-docker-hardened-5.9-RELEASE-2\n")
        with open(os.path.join(tolto, "tak", "logs", "takserver-messaging.log"), "w") as f:
            f.write("riga normale\nERROR SchemaManager: la versione dello schema non va (segreto-dei-certificati)\n")
        with open(os.path.join(nt, "costruzione", "takserver-aggiornamento.log"), "w") as f:
            f.write("#9 naming to takit/takserver:takserver-docker-hardened-5.9-RELEASE-2 done\n")
        with open(os.path.join(nt, "aggiornamento.json"), "w") as f:
            json.dump({"fase": "avvio", "da": {"versione": "5.8-RELEASE-103"}}, f)
        self.scrivi_docker()
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        testo = self.rapporto()
        self.assertIn("--- aggiornamento del pacchetto INTERROTTO (il suo diario)\n{\"fase\": \"avvio\"", testo)
        self.assertIn("--- tentativo non riuscito (takserver-docker-hardened-5.9-RELEASE-2), takserver-messaging.log: errori\n"
                      "ERROR SchemaManager: la versione dello schema non va (•••)", testo)
        self.assertNotIn("riga normale\nERROR SchemaManager", testo)
        self.assertIn("takserver-aggiornamento.log: ultime righe\n#9 naming to", testo)
        self.assertNotIn("pacchetto di prima, tenuto", testo)


if __name__ == "__main__":
    unittest.main()
