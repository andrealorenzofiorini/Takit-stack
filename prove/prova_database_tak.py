"""Il contenitore del database del TAK Server (alfa.54), dopo il laboratorio del 26 e 27/11/2026.

Tre cose, tutte attorno allo script ufficiale d'avvio, che non si cambia: l'involucro `servizi/avvio-db.sh` (toglie i
file rimasti da un arresto di forza, ferma PostgreSQL con garbo), il file dei servizi che lo monta, e la correzione
dell'archivio del diario (`sistema_il_diario` in `servizi/comune.sh`). Lo script ufficiale, `pg_ctl` e Docker sono
finti; le domande al database sono provate a mano su un PostgreSQL vero (vedi docs/decisioni.md, alfa.54)."""
import os
import signal
import subprocess
import sys
import time
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)

import finto  # noqa: E402

SERVIZI = os.path.join(RADICE, "moduli", "nucleo-tak", "servizi")
INVOLUCRO = os.path.join(SERVIZI, "avvio-db.sh")


def scrivi(percorso, testo, modo=0o644):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)
    os.chmod(percorso, modo)


def leggi(percorso):
    try:
        with open(percorso, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


class Involucro(unittest.TestCase):
    def setUp(self):
        self.t = finto.cartella_temporanea(self)
        self.dati, self.prese = os.path.join(self.t, "dati"), os.path.join(self.t, "prese")
        os.makedirs(self.dati)
        os.makedirs(self.prese)
        # lo script ufficiale: dice che cosa trova, "accende PostgreSQL" e resta li', come quello vero
        scrivi(os.path.join(self.t, "ufficiale.sh"), '#!/bin/bash\n'
               'echo "trovo: pid=$([ -e "$PGDATA/postmaster.pid" ] && echo si || echo no) segni=$(ls -A "$Q/prese" | wc -l) '
               'argomenti=$#" > "$Q/visto"\n'
               '[ -e "$Q/esce" ] && exit "$(cat "$Q/esce")"\n'
               '[ -e "$Q/senza-postgres" ] || echo 9 > "$PGDATA/postmaster.pid"\n'
               'exec sleep 300\n', 0o755)
        scrivi(os.path.join(self.t, "pg_ctl"), '#!/bin/bash\necho "$*" >> "$Q/fatto"\nrm -f "$PGDATA/postmaster.pid"\n', 0o755)
        self.ambiente = dict(os.environ, Q=self.t, PGDATA=self.dati, TAKIT_AVVIO_UFFICIALE=os.path.join(self.t, "ufficiale.sh"),
                             TAKIT_CARTELLE_PRESE=self.prese, TAKIT_PG_CTL=os.path.join(self.t, "pg_ctl"))

    def accendi(self):
        p = subprocess.Popen(["/bin/bash", INVOLUCRO], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env=self.ambiente, start_new_session=True)
        self.addCleanup(lambda: self._spegni_tutto(p))
        return p

    @staticmethod
    def _spegni_tutto(p):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
        if p.stdout:
            p.stdout.close()

    def aspetta(self, nome, secondi=10.0):
        fine = time.time() + secondi
        while time.time() < fine:
            if os.path.exists(os.path.join(self.t, nome)):
                return
            time.sleep(0.05)
        self.fail(f"non compare {nome}")

    def test_toglie_i_segni_di_un_arresto_di_forza_prima_di_lanciare_lo_script_ufficiale(self):
        """26/11/2026: nel file c'era 10, PostgreSQL aveva il 9 e il suo programma dei registri il 10."""
        scrivi(os.path.join(self.dati, "postmaster.pid"), "10\n/var/lib/postgresql/data\n")
        scrivi(os.path.join(self.prese, ".s.PGSQL.5432.lock"), "10\n")
        scrivi(os.path.join(self.prese, "altro.txt"), "non e' suo\n")
        p = self.accendi()
        self.aspetta("visto")
        self.assertEqual(leggi(os.path.join(self.t, "visto")).strip(), "trovo: pid=no segni=1 argomenti=0",
                         "lo script ufficiale parte con la cartella pulita; quello che non e' un segno resta")
        os.kill(p.pid, signal.SIGTERM)
        uscita, _ = p.communicate(timeout=15)
        self.assertIn("tolgo postmaster.pid rimasto dall'ultimo arresto (dentro c'era il numero 10)", uscita)

    def test_all_arresto_ferma_postgresql_con_garbo(self):
        p = self.accendi()
        self.aspetta("visto")
        time.sleep(0.3)                                    # il tempo che lo script finto "accenda PostgreSQL"
        os.kill(p.pid, signal.SIGTERM)
        uscita, _ = p.communicate(timeout=15)
        self.assertEqual(p.returncode, 0, uscita)
        self.assertEqual(leggi(os.path.join(self.t, "fatto")).strip(), f"stop -D {self.dati} -m fast -w -t 60")
        self.assertIn("PostgreSQL fermato.", uscita)
        self.assertFalse(os.path.exists(os.path.join(self.dati, "postmaster.pid")), "niente da togliere alla prossima partenza")

    def test_se_postgresql_non_e_acceso_all_arresto_non_c_e_niente_da_fermare(self):
        scrivi(os.path.join(self.t, "senza-postgres"), "")
        p = self.accendi()
        self.aspetta("visto")
        os.kill(p.pid, signal.SIGTERM)
        uscita, _ = p.communicate(timeout=15)
        self.assertEqual(p.returncode, 0, uscita)
        self.assertEqual(leggi(os.path.join(self.t, "fatto")), "")

    def test_se_lo_script_ufficiale_finisce_da_solo_il_contenitore_finisce_con_il_suo_codice(self):
        scrivi(os.path.join(self.t, "esce"), "7\n")
        p = self.accendi()
        p.communicate(timeout=15)
        self.assertEqual(p.returncode, 7, "cosi' Docker lo vede e lo fa ripartire")


class FileDeiServizi(unittest.TestCase):
    def test_il_database_parte_dall_involucro_e_ha_il_tempo_di_fermarsi(self):
        testo = leggi(os.path.join(SERVIZI, "compose.yaml"))
        db = testo.split("  nucleo-tak-db:")[1].split("  nucleo-tak-server:")[0]
        self.assertIn('entrypoint: ["/bin/bash", "/takit/avvio-db.sh"]', db)
        self.assertIn("- ${TAKIT_RADICE:?}/moduli/nucleo-tak/servizi/avvio-db.sh:/takit/avvio-db.sh:ro", db)
        self.assertIn("stop_grace_period: 90s", db)
        self.assertIn("- nucleo-tak-db:/var/lib/postgresql/data", db, "la cartella dei dati resta nel volume")
        self.assertTrue(os.access(INVOLUCRO, os.R_OK))
        self.assertEqual(os.stat(INVOLUCRO).st_mode & 0o004, 0o004, "nel contenitore lo legge un utente che non e' root")
        self.assertEqual(subprocess.run(["/bin/bash", "-n", INVOLUCRO]).returncode, 0)


class ArchivioDelDiario(unittest.TestCase):
    """`sistema_il_diario`: il pacchetto 5.8 accende un archivio del diario che non ha dove scrivere."""

    def setUp(self):
        self.t = finto.cartella_temporanea(self)
        # un Docker finto che fa da database: tiene modo e comando in due file, ALTER SYSTEM cambia il comando
        scrivi(os.path.join(self.t, "docker"), '#!/bin/bash\nQ="$(dirname "$0")"\ncase "$*" in\n'
               '  *"show archive_mode"*) cat "$Q/modo" 2>/dev/null ;;\n'
               '  *"show archive_command"*) cat "$Q/comando" 2>/dev/null ;;\n'
               '  *"ALTER SYSTEM SET archive_command = \'true\'"*) echo "ALTER" >> "$Q/fatto"; [ -e "$Q/sordo" ] || echo true > "$Q/comando" ;;\n'
               '  *pg_reload_conf*) echo "RELOAD" >> "$Q/fatto"; echo t ;;\nesac\n', 0o755)

    def lancia(self):
        programma = ('D="$1"; DB=takit-nucleo-tak-db-1; SERVER=takit-nucleo-tak-server-1; '
                     'source <(sed -n "/^chiedi_al_database()/,\\$p" "$2"); sistema_il_diario; echo "codice=$?"')
        r = subprocess.run(["/bin/bash", "-c", programma, "-", os.path.join(self.t, "docker"), os.path.join(SERVIZI, "comune.sh")],
                           capture_output=True, text=True, timeout=30, env=dict(os.environ, TAKIT_ATTESA_DIARIO="0"))
        return r.stdout

    def test_toglie_l_archivio_che_fallisce(self):
        scrivi(os.path.join(self.t, "modo"), "on\n")
        scrivi(os.path.join(self.t, "comando"), 'cp "%p" "/var/lib/postgresql/archivedir/%f"\n')
        testo = self.lancia()
        self.assertIn("✔ tolto l'archivio del diario", testo)
        self.assertIn("/var/lib/postgresql/archivedir/", testo, "dice che cosa c'era prima")
        self.assertEqual(leggi(os.path.join(self.t, "fatto")).split(), ["ALTER", "RELOAD"])
        self.assertIn("codice=0", testo)
        os.unlink(os.path.join(self.t, "fatto"))
        testo = self.lancia()                                # la seconda volta non tocca niente
        self.assertIn("✔ i file del diario vengono riusati", testo)
        self.assertEqual(leggi(os.path.join(self.t, "fatto")), "")

    def test_non_fa_mai_fallire_l_installazione(self):
        self.assertIn("codice=0", self.lancia())             # il database non risponde
        self.assertIn("non sono riuscito a chiedere", self.lancia())
        scrivi(os.path.join(self.t, "modo"), "off\n")
        self.assertIn("✔ l'archivio del diario e' spento", self.lancia())
        scrivi(os.path.join(self.t, "modo"), "on\n")
        scrivi(os.path.join(self.t, "comando"), "cp %p /altrove/%f\n")
        scrivi(os.path.join(self.t, "sordo"), "")            # l'impostazione non cambia (per esempio: data dalla riga di comando)
        testo = self.lancia()
        self.assertIn("! Non sono riuscito a togliere l'archivio del diario", testo)
        self.assertIn("codice=0", testo)


if __name__ == "__main__":
    unittest.main()
