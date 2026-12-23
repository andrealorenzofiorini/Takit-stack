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

    def scrivi_docker(self, rotto=False, hub=False):
        # con hub=True ci sono anche i contenitori dell'Hub di ICARO: uno sta sulla rete del server, e Docker al posto
        # del suo indirizzo scrive "invalid IP" (rapporto di takit lab del 14/12/2026)
        elenco = "echo abc123; echo def456" if hub else "echo abc123"
        nomi = ("printf '%s\\n' takit-nucleo-tak-server-1 takit-hub-icaro-pagine-1 takit-hub-icaro-db-1 takit-hub-icaro-api-1" if hub
                else 'echo "takit-nucleo-tak-server-1 Up 2 hours"')
        with open(self.docker, "w") as f:
            f.write("#!/bin/bash\nexit 1\n" if rotto else f"""#!/bin/bash
case "$1" in
  ps) if [ "$2" = "-aq" ]; then {elenco}; else {nomi}; fi ;;
  inspect) if [ "$4" = def456 ]; then echo "/takit-hub-icaro-api-1 riavvii=0 fermato-per-memoria=false indirizzo=invalid IP "
           else echo "/takit-nucleo-tak-server-1 riavvii=3 fermato-per-memoria=true indirizzo=172.18.0.4"; fi ;;
  stats) echo "takit-nucleo-tak-server-1 3% 3.1GiB / 7.6GiB" ;;
  logs) case "$*" in
          *takit-hub-icaro-api-1) echo "2026-12-14T21:00:00Z ERROR geocoder: timeout dopo 10 s"
                                  echo "2026-12-14T21:00:01Z GET /api/health 200"
                                  # (16/12/2026) righe del lavoratore di takit lab: lavori riusciti con dentro "error",
                                  # e un download che riscrive la riga con "\r" e nasconde il messaggio che conta
                                  echo '2026-12-14T21:00:02Z {{"ok": true, "blocks": {{"ok": 117, "error": 0}}, "error": null}}'
                                  echo "2026-12-14T21:00:03Z   {{'day': '2026-12-14', 'found': 30, 'complete': True, 'errors': []}}"
                                  printf '2026-12-14T21:00:04Z \r1-sfc.grib2:   0%%|  | 0/224\rRecovering from HTTP error [503 Service Unavailable], attempt 2 of 500\r1-sfc.grib2: 100%%|##| 224/224\r\n'
                                  echo '2026-12-14T21:00:05Z {{"ok": false, "error": "timeout del fornitore"}}'; exit 0 ;;
          *takit-hub-icaro-pagine-1) for i in 1 2; do
                                       echo '2026-12-16T07:11:57Z 2026/12/16 07:11:57 [error] 31#31: *2458 open() "/mnt/nvme/icaro-tiles/local-topo/alps-basemap.pmtiles" failed (2: No such file or directory), client: 172.18.0.1'
                                     done
                                     echo '2026-12-16T07:11:58Z 2026/12/16 07:11:58 [error] 34#34: *2435 open() "/mnt/nvme/icaro-tiles/local-topo/alps-terrain.pmtiles" failed (2: No such file or directory), client: 172.18.0.1'
                                     exit 0 ;;
          *takit-nucleo-tak-db-1) [ -n "{'1' if hub else ''}" ] && exit 0 ;;
        esac
        echo "registro: chiave-del-login"; echo 'password="pippo-123456" Authorization: Bearer abcdefghij0123456789'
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
        self.assertIn("ripetere il rapporto quando e' acceso da almeno dieci minuti", r.stdout)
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
        # (23/12/2026) da dove il server e il login cercano il fornitore di posta
        self.assertIn("--- email del login: i DNS del server", testo)
        self.assertIn("--- email del login: i DNS del suo contenitore", testo)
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

    def test_i_collegamenti_respinti_sulla_porta_dei_telefoni_si_contano(self):
        """(14/12/2026) Nel rapporto di takit lab 40 delle 45 righe di errore del registro dei messaggi erano collegamenti
        di programmi che esplorano internet, respinti perche' senza certificato: coprivano le altre. Ora si contano per
        indirizzo, e le altre righe restano. Anche una riga tagliata a meta' si riconosce."""
        respinto = ("2026-12-14-17:00:24.166 [epollEventLoopGroup-4-16] ERROR c.b.m.n.n.h.NioNettyHandlerBase - NioNettyServerHandler "
                    "error. Cause: io.netty.handler.ssl.NotSslRecordException: not an SSL/TLS record. Additional info: Remote "
                    "address: {}; Remote port: 42142; Local port: 8089; Certificate error: peer not verified; ")
        stretta = ("2026-12-14-17:00:24.666 [epollEventLoopGroup-4-7] ERROR c.b.m.n.n.h.NioNettyHandlerBase - NioNettyServerHandler "
                   "error. Cause: io.netty.handler.ssl.ReferenceCountedOpenSslEngine$OpenSslHandshakeException: error:100000c0:SSL "
                   "routines:OPENSSL_internal:PEER_DID_NOT_RETURN_A_CERTIFICATE. Additional info: Remote address: 43.165.62.54; "
                   "Remote port: 42168; Local port: 8089; Certificate error: peer not ver")
        # (16/12/2026) chi chiude prima di presentare un certificato: nel rapporto del 16/12 erano 19 righe su 21
        interrotto = ("2026-12-16-10:18:35.224 [epollEventLoopGroup-4-16] ERROR c.b.m.n.n.h.NioNettyHandlerBase - NioNettyServerHandler "
                      "error. Cause: recvAddress(..) failed with error(-104): Connection reset by peer. Additional info: Remote "
                      "address: 66.132.172.189; Remote port: 17006; Local port: 8089; Certificate error: peer not verified; ")
        telefono = ("2026-12-14-21:19:09.742 [epollEventLoopGroup-4-9] ERROR c.b.m.n.n.h.NioNettyHandlerBase - NioNettyServerHandler "
                    "error. Cause: recvAddress(..) failed with error(-104): Connection reset by peer. Additional info: Remote "
                    "address: 2.196.93.225; Remote port: 21200; Local port: 8089; Peer certificate Subject DN: CN=prova; ")
        iscritto = "2026-12-14-21:22:26.653 [epollEventLoopGroup-4-14] INFO c.b.m.s.DistributedSubscriptionManager - Added Subscription"
        tak = os.path.join(self.base, "dati", "nucleo-tak", "pacchetto-aperto", "tak", "logs")
        with open(os.path.join(tak, "takserver-messaging.log"), "w") as f:
            f.write("\n".join([respinto.format("43.165.62.54"), stretta, respinto.format("193.176.31.199"), interrotto, telefono,
                               iscritto]) + "\n")
        self.scrivi_docker()
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        testo = self.rapporto()
        riassunto = ("(tolte 4 righe di collegamenti senza un certificato valido, respinti o interrotti, da 3 indirizzi: "
                     "43.165.62.54 (2), 193.176.31.199 (1), 66.132.172.189 (1). Su una porta aperta su internet sono normali; "
                     "se in questo elenco c'e' un telefono dell'organizzazione, non e' riuscito a presentare il suo certificato)")
        errori = testo.split("--- takserver-messaging.log: errori e avvisi recenti\n")[1].split("\n---")[0]
        self.assertEqual(errori, telefono + "\n" + riassunto + "\n(fine elenco)\n")
        ultime = testo.split("--- takserver-messaging.log: ultime righe\n")[1].split("\n---")[0]
        self.assertEqual(ultime, telefono + "\n" + iscritto + "\n" + riassunto + "\n")
        # gli altri registri, senza collegamenti respinti, non hanno il riassunto
        api = testo.split("--- takserver-api.log: errori e avvisi recenti\n")[1].split("\n---")[0]
        self.assertEqual(api, "ERROR exception connecting to LDAP con •••\n(fine elenco)\n")
        # un conteggio a zero non e' un errore (fino alla 2.6.1: "0" e poi "finito con codice 1")
        conta = testo.split("PostgreSQL non e' pronto (ultime 48 ore)\n")[1].split("\n---")[0]
        self.assertEqual(conta, "0\n")

    def test_l_hub_di_icaro_ha_la_sua_sezione(self):
        """(14/12/2026) Fino alla 2.6.1 il rapporto non diceva nulla dell'Hub di ICARO. Se c'e': il controllo del suo pulsante e
        gli errori recenti di ogni contenitore. Senza Hub la sezione non c'e' (le prove sopra)."""
        self.scrivi_docker(hub=True)
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        testo = self.rapporto()
        hub = testo.split("\n======== Hub di ICARO\n")[1]
        controllo = hub.split("--- il risultato di \"Controlla l'Hub di ICARO\"\n")[1].split("\n---")[0]
        self.assertIn("== Hub di ICARO\nERRORE: l'Hub non risponde.", controllo)          # qui non c'e' un Hub che risponde
        self.assertIn("(finito con codice 1 dopo", controllo)
        # (16/12/2026) i lavori riusciti non sono errori; il messaggio nascosto da "\r" si vede, con l'ora della sua riga;
        # un errore vero resta
        self.assertIn("--- takit-hub-icaro-api-1: errori e avvisi (ultime 24 ore)\n"
                      "2026-12-14T21:00:00Z ERROR geocoder: timeout dopo 10 s\n"
                      "2026-12-14T21:00:04Z Recovering from HTTP error [503 Service Unavailable], attempt 2 of 500\n"
                      '2026-12-14T21:00:05Z {"ok": false, "error": "timeout del fornitore"}\n(fine elenco)\n', hub)
        for tolto in ("GET /api/health 200", '"ok": true', "'errors': []", "grib2"):
            self.assertNotIn(tolto, hub)
        # le carte che non ci sono: contate, non elencate
        self.assertIn("--- takit-hub-icaro-pagine-1: errori e avvisi (ultime 24 ore)\n(tolte 3 righe di file chiesti alle "
                      "pagine che non ci sono: /mnt/nvme/icaro-tiles/local-topo/alps-basemap.pmtiles (2), "
                      "/mnt/nvme/icaro-tiles/local-topo/alps-terrain.pmtiles (1))\n(fine elenco)\n", hub)
        self.assertLess(hub.index("takit-hub-icaro-api-1:"), hub.index("takit-hub-icaro-db-1:"))
        self.assertLess(hub.index("takit-hub-icaro-db-1:"), hub.index("takit-hub-icaro-pagine-1:"))
        # un registro del database vuoto lo dice (fino alla 2.7.0 restava una sezione vuota)
        self.assertIn("--- database del TAK Server: registro, ultime righe\n(nessuna riga nelle ultime 48 ore)\n", testo)
        # un contenitore senza indirizzo proprio non e' un errore: il rapporto lo dice a parole
        self.assertIn("/takit-hub-icaro-api-1 riavvii=0 fermato-per-memoria=false indirizzo=nessuno (rete del server, o contenitore fermo)",
                      testo)
        self.assertNotIn("invalid IP", testo)

    def test_la_sorveglianza_dice_che_cosa_non_e_a_posto(self):
        """(16/12/2026) Andrea usa il rapporto anche per un controllo generale, ma il rapporto non diceva che cosa vede la
        sorveglianza. Ora c'e' l'ultimo giro: quello che non e' a posto per intero, e quanti controlli sono a posto."""
        import time
        self.scrivi_docker()
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("\n======== Sorveglianza\n\n--- l'ultimo giro: quello che non e' a posto\n"
                      "(nessun giro di sorveglianza registrato)\n", self.rapporto())
        adesso = int(time.time())
        lavoro = os.path.join(self.base, "lavoro")
        with open(os.path.join(lavoro, "salute.json"), "w") as f:
            json.dump({"quando": adesso - 150, "ultimo_avviso": "mandato a 1 indirizzo",
                       "moduli": {"nucleo-tak": {"tipo": "ok", "nome": "TAK Server", "testo": "risponde"},
                                  "copie": {"tipo": "errore", "nome": "Backup", "testo": "l'ultimo backup ha 3 giorni",
                                            "da": 1797379200},
                                  "revisione": {"tipo": "ignoto", "nome": "Revisione", "testo": ""}},
                       "server": [{"id": "codice", "nome": "Codice dal telefono per gli amministratori", "tipo": "avviso",
                                   "testo": "Amministratore senza codice dal telefono da 50 ore: amministratore-di-prova."},
                                  {"id": "disco", "nome": "Disco", "tipo": "ok", "testo": "pieno al 30%"},
                                  {"id": "orologio", "nome": "Orologio", "tipo": "ok", "testo": "giusto"}]}, f)
        with open(os.path.join(lavoro, "pausa-avvisi.json"), "w") as f:
            json.dump({"fino": 4102444800}, f)
        r = self.lancia()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        sezione = self.rapporto().split("\n======== Sorveglianza\n")[1].split("\n========")[0]
        self.assertIn("ultimo giro: " + time.strftime("%d/%m %H:%M UTC", time.gmtime(adesso - 150)) + ", 2 minuti prima del "
                      "rapporto\n", sezione)
        self.assertIn("\n! modulo Backup: l'ultimo backup ha 3 giorni (dal 16/12 00:00 UTC)\n"
                      "! Codice dal telefono per gli amministratori: Amministratore senza codice dal telefono da 50 ore: "
                      "amministratore-di-prova.\nnon misurati: Revisione\nmoduli a posto: 1 su 3; controlli del server a posto: 2 su 3\n"
                      "avvisi per posta in pausa fino alle 01/01 00:00 UTC\navviso per posta di quel giro: mandato a 1 indirizzo\n",
                      sezione)
        self.assertNotIn("TAK Server", sezione)                     # quello che e' a posto si conta, non si elenca


if __name__ == "__main__":
    unittest.main()
