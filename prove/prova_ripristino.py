"""Prove del ripristino dei backup: sullo stesso server e su un server nuovo con lo stesso dominio, con il motore vero,
un Docker finto, gpg vero; i rifiuti prima di toccare qualcosa; i file "rimetti" veri dei moduli (rete radio, registro
dei programmi) e, dove c'e' PostgreSQL, quello che rimette un database, su un database vero."""
import contextlib
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import unittest.mock
from unittest import mock
from collections import namedtuple

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import copie  # noqa: E402
import finto  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402
import ripristino  # noqa: E402
import salute  # noqa: E402

CHIAVE = "chiave-di-prova-lunga-abbastanza-0123456789"
COMPOSE = "services:\n  {nome}:\n    image: docker.io/library/busybox:${{{variabile}:-1}}\n"
ESPORTA = '#!/bin/sh\ncp "$TAKIT_DATI/identita/db-finto.txt" "$TAKIT_COPIA_CARTELLA/db.sql"\necho esportato\n'
RIMETTI = ('#!/bin/sh\nif [ -f "$TAKIT_DATI/identita/guasto-db" ]; then echo "ERRORE: il database non si carica"; exit 1; fi\n'
           'cp "$TAKIT_COPIA_CARTELLA/db.sql" "$TAKIT_DATI/identita/db-finto.txt"\necho "✔ database rimesso"\n')


def zitto(funzione, *argomenti):
    testo = io.StringIO()
    with contextlib.redirect_stdout(testo):
        codice = funzione(*argomenti)
    return codice, testo.getvalue()


def leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        return f.read()


def scrivi(percorso, testo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write(testo)


def in_breve(uscita):
    import takit_console
    return takit_console.in_breve(uscita)


class Banco(unittest.TestCase):
    """Uno stack finto con tre moduli che si installano (ingresso, identita, dopo), la posta, e uno o piu' server finti
    che lo usano, ognuno con le sue cartelle e lo stesso dominio."""

    VERSIONE_DELLA_CONSOLE = "2.0.0-alfa.23"

    def setUp(self):
        def m(mid, **cambi):
            return finto.modulo(mid, formato=9, stato="pronto", **cambi)
        moduli = {
            "ingresso": m("ingresso", offre=["https"], servizi={"file": "servizi/compose.yaml"},
                          indirizzi=[{"tipo": "porta", "valore": 443, "accesso": "pubblico"}],
                          dati=[{"nome": "certificati", "tipo": "cartella", "nota": "Serve.", "percorso": "caddy"}]),
            "identita": m("identita", richiede=["ingresso"], usa=["https"], segreti=["IDENTITA_DB"],
                          servizi={"file": "servizi/compose.yaml"},
                          versione={"variabile": "IDENTITA_VERSIONE", "provata": "2.0"},
                          dati=[{"nome": "database", "tipo": "database", "nota": "Serve.", "esporta": "copie/esporta.sh",
                                 "rimetti": "copie/rimetti.sh"},
                                {"nome": "configurazione", "tipo": "file", "nota": "Serve.", "percorso": "conf/base.xml"}]),
            "dopo": m("dopo", richiede=["identita"], usa=["https"], servizi={"file": "servizi/compose.yaml"},
                      segreti=["DOPO_UNO"]),
            "posta": m("posta", tipo="strumento", segreti=["POSTA_UTENTE", "POSTA_PASSWORD"],
                       segreti_forniti=["POSTA_UTENTE", "POSTA_PASSWORD"],
                       origine={"progetto": "takit-stack", "indirizzo": "", "licenza": "AGPL-3.0", "uso": "interno"}),
        }
        grezzi = {f"moduli/{x}/servizi/compose.yaml": COMPOSE.format(nome=x, variabile=x.upper() + "_VERSIONE")
                  for x in ("ingresso", "identita", "dopo")}
        grezzi.update({"moduli/identita/copie/esporta.sh": ESPORTA, "moduli/identita/copie/rimetti.sh": RIMETTI,
                       "console/takit_console.py": f'VERSIONE = "{self.VERSIONE_DELLA_CONSOLE}"\n'})
        self.radice = finto.scrivi_repository(self, {"moduli": moduli, "profili": {"centrale": finto.profilo(
            "centrale", ["dopo", "identita", "ingresso", "posta"])}}, grezzi=grezzi)
        finti = finto.cartella_temporanea(self)
        self.chiamate = os.path.join(finti, "docker.txt")
        self.docker = os.path.join(finti, "docker")
        scrivi(self.docker, f'#!/bin/sh\necho "$@" >> {self.chiamate}\nexit 0\n')
        os.chmod(self.docker, 0o755)

    def server(self, nome="primo", chiave=CHIAVE, con_posta=False):
        """Un server finto: le sue cartelle, il suo file dell'impianto, i suoi segreti."""
        base = os.path.join(finto.cartella_temporanea(self), nome)
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": self.radice,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "motore": os.path.join(base, "motore"), "docker": self.docker,
             "copie": {"cartella": os.path.join(base, "copie"), "tieni": 5}}
        if con_posta:
            d["posta"] = {"server": "smtp.esempio.org", "porta": 587, "mittente": "takit@esempio.org",
                          "destinatari": ["anna@esempio.org"]}
        for x in ("lavoro", "dati"):
            os.makedirs(d[x])
        scrivi(d["segreti"], f"COPIE_CHIAVE_CIFRATURA={chiave}\n" + ("POSTA_UTENTE=anna\nPOSTA_PASSWORD=di-questo-server\n"
                                                                      if con_posta else ""))
        os.chmod(d["segreti"], 0o600)
        file = os.path.join(base, "impianto.json")
        scrivi(file, json.dumps(d))
        return file, lib.leggi_impianto(file)

    def fai(self, file, mid, che_cosa):
        codice, testo = zitto(motore.main, ["modulo", "--fai", che_cosa, "--modulo", mid, "--impianto", file])
        self.assertEqual(codice, 0, testo)

    def installa_e_riempi(self, file, imp):
        for mid in ("ingresso", "identita"):
            self.fai(file, mid, "installa")
        scrivi(os.path.join(imp.dati, "ingresso", "caddy", "certificati", "lab.pem"), "certificato di allora")
        scrivi(os.path.join(imp.dati, "identita", "db-finto.txt"), "utenti: anna\n")
        scrivi(os.path.join(imp.dati, "identita", "conf", "base.xml"), "<v1/>")

    def backup(self, imp):
        codice, testo = zitto(copie.fai_copia, imp)
        self.assertEqual(codice, 0, testo)
        return copie.copie_presenti(imp)[-1]

    def cambia_tutto(self, imp):
        scrivi(os.path.join(imp.dati, "ingresso", "caddy", "certificati", "lab.pem"), "certificato nuovo")
        scrivi(os.path.join(imp.dati, "ingresso", "caddy", "in-piu.txt"), "nato dopo il backup")
        scrivi(os.path.join(imp.dati, "identita", "db-finto.txt"), "utenti: anna, bruno\n")
        scrivi(os.path.join(imp.dati, "identita", "conf", "base.xml"), "<v2/>")

    def rimetti(self, file, quale="ultimo", chiave=CHIAVE):
        imp = lib.leggi_impianto(file)
        return zitto(ripristino.rimetti, file, imp, [quale, chiave])

    def docker_ha_fatto(self):
        try:
            return [r for r in leggi(self.chiamate).strip().split("\n") if r]
        except OSError:
            return []

    def riscrivi_il_backup(self, imp, nome, cambia):
        """Apre un backup, cambia l'inventario e lo richiude cifrato con la stessa chiave."""
        lavoro = finto.cartella_temporanea(self)
        file = os.path.join(imp.copie["cartella"], nome)
        self.assertIsNone(copie.apri(file, os.path.join(lavoro, "p.tar.gz"), CHIAVE))
        dentro = os.path.join(lavoro, "x")
        with tarfile.open(os.path.join(lavoro, "p.tar.gz")) as t:
            t.extractall(dentro, filter="tar")
        inv = json.loads(leggi(os.path.join(dentro, "inventario.json")))
        cambia(inv)
        scrivi(os.path.join(dentro, "inventario.json"), json.dumps(inv))
        with tarfile.open(os.path.join(lavoro, "n.tar.gz"), "w:gz") as t:
            t.add(dentro, arcname=".")
        os.unlink(file)
        self.assertIsNone(copie.cifra(os.path.join(lavoro, "n.tar.gz"), file, CHIAVE))


class StessoServer(Banco):
    def test_un_backup_rimesso_riporta_tutti_i_dati_e_lascia_la_strada_per_tornare_indietro(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        self.cambia_tutto(imp)
        os.unlink(self.chiamate)
        rimasta = os.path.join(imp.copie["cartella"], ".ripristino-fermato-a-meta", "dentro", "impianto", "segreti.env")
        scrivi(rimasta, "SEGRETO=in-chiaro\n")
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 0, testo)
        self.assertFalse(os.path.exists(os.path.dirname(os.path.dirname(os.path.dirname(rimasta)))),
                         "la cartella di un ripristino fermato a meta' (segreti in chiaro) si toglie")
        caddy = os.path.join(imp.dati, "ingresso", "caddy")
        self.assertEqual(leggi(os.path.join(caddy, "certificati", "lab.pem")), "certificato di allora")
        self.assertFalse(os.path.exists(os.path.join(caddy, "in-piu.txt")), "la cartella torna com'era, senza file in piu'")
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "db-finto.txt")), "utenti: anna\n")
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "conf", "base.xml")), "<v1/>")
        self.assertEqual(glob.glob(os.path.join(imp.dati, "**", "*" + ripristino.PRIMA), recursive=True), [],
                         "dopo un ripristino riuscito non restano copie di prima")
        # il backup di prima: c'e', e contiene com'era (i dati cambiati)
        presenti = copie.copie_presenti(imp)
        self.assertEqual(len(presenti), 2)
        self.assertIn(ripristino.nome_corto(presenti[-1]), testo)
        # ogni modulo spento, rimesso e riacceso, nell'ordine di accensione; alla fine l'ingresso rilegge gli indirizzi
        fatto = [(x.split("/moduli/")[1].split("/")[0], {"-d": "up"}.get(x.split()[-1], x.split()[-1]))
                 for x in (r.split(" -f ")[-1] for r in self.docker_ha_fatto() if r.startswith("compose "))]
        self.assertEqual([x for x in fatto if x[1] != "restart"],
                         [("ingresso", "stop"), ("ingresso", "up"), ("identita", "stop"), ("identita", "up")])
        self.assertEqual(fatto[-1], ("ingresso", "restart"))
        self.assertFalse(os.path.exists(imp.p(*salute.PAUSA)), "la pausa degli avvisi messa dal ripristino si toglie")
        breve = in_breve(testo)
        self.assertTrue(breve[0].startswith(f"✔ Ripristinato il backup {ripristino.nome_corto(nome)}"), breve)
        self.assertTrue(any("Backup preliminare dello stato precedente" in r for r in breve), breve)
        self.assertNotIn(CHIAVE, testo)
        self.assertNotIn("== In breve\n✔ Ingresso", testo, "le righe In breve del motore stanno rientrate")

    def test_un_modulo_che_alla_fine_non_risponde_non_passa_per_riuscito(self):
        """Laboratorio, 26/11/2026: il TAK Server provato e trovato a posto, poi fermato da quello che e' venuto dopo."""
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        viste = []

        def misura(s, imp, mid):
            viste.append(mid)
            return ({"tipo": "errore", "testo": "il database non risponde\n  da dentro il suo contenitore"}
                    if mid == "identita" else {"tipo": "ok", "testo": ""})

        with mock.patch.object(ripristino.salute, "misura", misura), mock.patch.dict(os.environ, {"TAKIT_ATTESA_FINALE": "0"}):
            codice, testo = self.rimetti(file)
        self.assertEqual(codice, 1, testo)
        self.assertEqual(viste, ["ingresso", "identita"])
        self.assertIn("== Controllo finale\n  ✔ Ingresso", testo)
        breve = in_breve(testo)
        self.assertTrue(any(r.startswith("ERRORE: ") and "al termine del ripristino non risponde: il database non risponde da dentro"
                            in r for r in breve), breve)
        self.assertTrue(breve[0].startswith("ERRORE: "), "la prima riga è quella che conta")
        self.assertTrue(any("\"Riavvia\"" in r for r in breve), breve)

    def test_il_controllo_finale_aspetta_chi_sta_ripartendo(self):
        file, imp = self.server()
        s = lib.carica_stack(imp)
        risposte = iter(["errore", "errore", "ok"])
        with mock.patch.object(ripristino.salute, "misura", lambda s, imp, mid: {"tipo": next(risposte), "testo": "x"}), \
                mock.patch.object(ripristino.time, "sleep", lambda secondi: None), \
                mock.patch.dict(os.environ, {"TAKIT_ATTESA_FINALE": "30"}):
            self.assertEqual(ripristino.controllo_finale(s, imp, ["ingresso"]), {})

    def test_la_chiave_sbagliata_non_tocca_niente(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        self.cambia_tutto(imp)
        codice, testo = self.rimetti(file, chiave="un-altra-chiave-lunga-abbastanza-99")
        self.assertEqual(codice, 2, testo)
        self.assertIn("non apre questo backup", testo)
        self.assertIn("Nessuna modifica", testo)
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "db-finto.txt")), "utenti: anna, bruno\n")
        self.assertEqual(len(copie.copie_presenti(imp)), 1, "nessun backup di prima: non si e' cominciato")

    def test_la_chiave_si_puo_incollare_con_il_suo_nome_davanti(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        codice, testo = self.rimetti(file, chiave="COPIE_CHIAVE_CIFRATURA=" + CHIAVE)
        self.assertEqual(codice, 0, testo)

    def test_si_sceglie_un_backup_per_nome(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        os.rename(os.path.join(imp.copie["cartella"], nome), os.path.join(imp.copie["cartella"], "takit-20260101-000000.tar.gz.gpg"))
        self.cambia_tutto(imp)
        self.backup(imp)
        codice, testo = self.rimetti(file, quale="takit-20260101-000000")
        self.assertEqual(codice, 0, testo)
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "conf", "base.xml")), "<v1/>")
        for sbagliato in ("takit-2026", "ultimissimo", "../takit-20260101-000000"):
            with self.subTest(sbagliato=sbagliato):
                codice, testo = self.rimetti(file, quale=sbagliato)
                self.assertEqual(codice, 2)
        codice, testo = self.rimetti(file, quale="takit-20250101-000000")
        self.assertEqual(codice, 2)
        self.assertIn("non c'è", testo)

    def test_un_database_che_non_si_carica_lascia_il_modulo_com_era_e_gli_altri_vanno_avanti(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        self.cambia_tutto(imp)
        scrivi(os.path.join(imp.dati, "identita", "guasto-db"), "")
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 1, testo)
        self.assertEqual(leggi(os.path.join(imp.dati, "ingresso", "caddy", "certificati", "lab.pem")), "certificato di allora")
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "db-finto.txt")), "utenti: anna, bruno\n")
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "conf", "base.xml")), "<v2/>",
                         "se il database non si rimette, nemmeno i file: meta' e meta' sarebbe peggio")
        breve = in_breve(testo)
        self.assertTrue(any(r.startswith("ERRORE: Identita:") and "ripartito con i dati di prima" in r for r in breve), breve)
        self.assertTrue(any("Aggiorna l'installazione" in r for r in breve), breve)
        self.assertIn("identita", lib.leggi_installati(imp))
        self.assertTrue(lib.leggi_installati(imp)["identita"]["acceso"], "il modulo e' stato riacceso")

    def test_un_modulo_installato_dopo_il_backup_resta_com_e(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        self.fai(file, "dopo", "installa")
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 0, testo)
        self.assertIn("dopo", lib.leggi_installati(imp))
        self.assertTrue(any("Dopo non c'era nel backup" in r for r in in_breve(testo)), in_breve(testo))

    def test_la_versione_torna_quella_del_backup(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        lib.scrivi_json(imp.p("versioni.json"), {"identita": "1.5"})
        self.backup(imp)
        lib.scrivi_json(imp.p("versioni.json"), {"identita": "2.0"})          # aggiornato dopo il backup
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(lib.leggi_json(imp.p("versioni.json"))["identita"], "1.5")
        self.assertIn("IDENTITA_VERSIONE=1.5", leggi(os.path.join(imp.motore, "ambiente.env")))

    def test_mentre_un_altra_copia_lavora_non_si_comincia(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        with copie.blocco(imp):
            codice, testo = self.rimetti(file)
            self.assertEqual(codice, 1)
            self.assertIn("in corso", testo)
            codice, testo = zitto(copie.fai_copia, imp, True)
            self.assertEqual(codice, 0, "di notte si salta e basta")
            codice, testo = zitto(copie.fai_copia, imp)
            self.assertEqual(codice, 1)
            self.assertEqual(zitto(copie.verifica, imp)[0], 1)

    def test_una_pausa_degli_avvisi_messa_da_chi_amministra_resta(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        zitto(salute.pausa, imp, 240)
        prima = lib.leggi_json(imp.p(*salute.PAUSA))
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(lib.leggi_json(imp.p(*salute.PAUSA)), prima)

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() == 0, "solo l'amministratore puo' dare un file a un altro")
    def test_i_file_tornano_dei_loro_proprietari(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        pem = os.path.join(imp.dati, "ingresso", "caddy", "certificati", "lab.pem")
        os.chown(pem, 1000, 1000)
        os.chown(os.path.dirname(pem), 1000, 1000)
        os.chmod(pem, 0o640)
        self.backup(imp)
        self.cambia_tutto(imp)
        os.chown(pem, 0, 0)
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 0, testo)
        st = os.stat(pem)
        self.assertEqual((st.st_uid, st.st_gid, st.st_mode & 0o777), (1000, 1000, 0o640))
        self.assertEqual(os.stat(os.path.dirname(pem)).st_uid, 1000)


class Rifiuti(Banco):
    """Quello che non va si vede prima di toccare qualcosa: nessun backup di prima, nessun modulo spento."""

    def prova_rifiuto(self, cambia, attesa):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        self.riscrivi_il_backup(imp, nome, cambia)
        self.cambia_tutto(imp)
        os.unlink(self.chiamate)
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 2, testo)
        self.assertIn(attesa, testo)
        self.assertIn("Nessuna modifica", testo)
        self.assertEqual(self.docker_ha_fatto(), [])
        self.assertEqual(len(copie.copie_presenti(imp)), 1)
        self.assertEqual(leggi(os.path.join(imp.dati, "identita", "db-finto.txt")), "utenti: anna, bruno\n")
        return testo

    def test_un_backup_di_un_altro_server(self):
        self.prova_rifiuto(lambda inv: inv.update(dominio="altro.esempio.org"), "è del server altro.esempio.org")

    def test_un_backup_di_prima_della_alfa_23(self):
        self.prova_rifiuto(lambda inv: inv.update(formato=1), "non supportava ancora il ripristino dei backup")

    def test_un_backup_incompleto(self):
        def incompleto(inv):
            inv["completa"] = False
            inv["voci"][0].update(stato="mancante")
        testo = self.prova_rifiuto(incompleto, "è incompleto (mancano: ")
        self.assertIn("identita: database", testo)

    def test_un_backup_fatto_con_uno_stack_piu_nuovo(self):
        self.prova_rifiuto(lambda inv: inv["stack"].update(versione="2.0.0-alfa.40"), "prima aggiornare lo stack")

    def test_un_backup_senza_moduli(self):
        self.prova_rifiuto(lambda inv: inv.update(installati={}), "non contiene alcun modulo installato")

    def test_un_modulo_che_lo_stack_non_conosce(self):
        self.prova_rifiuto(lambda inv: inv["installati"].update(radar={"versione": "", "acceso": True}),
                           "il modulo radar, che questo stack non conosce")

    def test_poco_spazio(self):
        uso = namedtuple("uso", "total used free")(1, 1, 1000)
        with unittest.mock.patch.object(ripristino.shutil, "disk_usage", return_value=uso):
            self.prova_rifiuto(lambda inv: None, "spazio insufficiente")

    def test_un_dato_esportato_che_la_scheda_non_sa_rimettere(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        self.backup(imp)
        scheda = os.path.join(self.radice, "moduli", "identita", "modulo.json")
        m = json.loads(leggi(scheda))
        del m["dati"][0]["rimetti"]
        scrivi(scheda, json.dumps(m))
        codice, testo = self.rimetti(file)
        self.assertEqual(codice, 2, testo)
        self.assertIn("la scheda non indica come si ripristina \"database\"", testo)


class ServerNuovo(Banco):
    def test_su_un_server_appena_installato_installa_i_moduli_e_rimette_i_dati(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        lib.scrivi_json(imp.p("versioni.json"), {"identita": "1.5"})
        lib.scrivi_json(imp.p(*lib.RISPOSTE), {"identita": {"organizzazione": "CNSAS"}})
        nome = self.backup(imp)
        segreti_di_allora = lib.leggi_segreti(imp)
        # il server di prima e' perso; su quello nuovo c'e' solo lo stack, con una chiave dei backup sua
        file2, imp2 = self.server("nuovo", chiave="chiave-del-server-nuovo-lunga-abbastanza", con_posta=True)
        os.makedirs(imp2.copie["cartella"])
        shutil.copy2(os.path.join(imp.copie["cartella"], nome), imp2.copie["cartella"])
        os.unlink(self.chiamate)
        attesa = imp2.p(*ripristino.PRIMA_INSTALLAZIONE)
        lib.scrivi_json(attesa, {"attiva": True, "da": 1, "ripristino": True})     # come lo lascia installa.sh (2.9.1)
        codice, testo = self.rimetti(file2)
        self.assertEqual(codice, 0, testo)
        self.assertFalse(os.path.exists(attesa), "ripristinato: la guida del ripristino ha finito")
        self.assertEqual(sorted(lib.leggi_installati(imp2)), ["identita", "ingresso"])
        self.assertEqual(leggi(os.path.join(imp2.dati, "ingresso", "caddy", "certificati", "lab.pem")), "certificato di allora")
        self.assertEqual(leggi(os.path.join(imp2.dati, "identita", "db-finto.txt")), "utenti: anna\n")
        self.assertEqual(leggi(os.path.join(imp2.dati, "identita", "conf", "base.xml")), "<v1/>")
        segreti = lib.leggi_segreti(imp2)
        self.assertEqual(segreti["IDENTITA_DB"], segreti_di_allora["IDENTITA_DB"], "i segreti dei moduli sono quelli del backup")
        self.assertEqual(segreti["COPIE_CHIAVE_CIFRATURA"], CHIAVE, "da adesso i backup si aprono con la chiave conservata")
        self.assertEqual(segreti["POSTA_PASSWORD"], "di-questo-server", "la posta impostata qui resta quella di qui")
        self.assertEqual(lib.leggi_json(imp2.p("versioni.json"))["identita"], "1.5")
        self.assertIn("1.5 (quella del backup)", testo)
        self.assertEqual(lib.leggi_json(imp2.p(*lib.RISPOSTE)), {"identita": {"organizzazione": "CNSAS"}})
        self.assertEqual(len(copie.copie_presenti(imp2)), 1, "su un server vuoto non c'e' niente da salvare prima")
        self.assertTrue(any("chiave inserita" in r for r in testo.split("\n")))
        # dopo, il server nuovo fa backup che si aprono con la chiave conservata
        nuovo = self.backup(lib.leggi_impianto(file2))
        self.assertIsNone(copie.apri(os.path.join(imp2.copie["cartella"], nuovo),
                                     os.path.join(finto.cartella_temporanea(self), "p"), CHIAVE))

    def test_un_modulo_gia_installato_con_altri_segreti_ferma_tutto(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        file2, imp2 = self.server("nuovo")
        for mid in ("ingresso", "identita"):
            self.fai(file2, mid, "installa")          # nascono segreti nuovi
        os.makedirs(imp2.copie["cartella"], exist_ok=True)
        shutil.copy2(os.path.join(imp.copie["cartella"], nome), imp2.copie["cartella"])
        codice, testo = self.rimetti(file2)
        self.assertEqual(codice, 2, testo)
        self.assertIn("già installato su questo server con segreti diversi da quelli del backup (IDENTITA_DB)", testo)
        self.assertIn("rispondere sì alla domanda sul ripristino di un backup", testo)

    def test_senza_la_posta_qui_si_prende_quella_del_backup(self):
        file, imp = self.server(con_posta=True)
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        file2, imp2 = self.server("nuovo")
        os.makedirs(imp2.copie["cartella"])
        shutil.copy2(os.path.join(imp.copie["cartella"], nome), imp2.copie["cartella"])
        codice, testo = self.rimetti(file2)
        self.assertEqual(codice, 0, testo)
        self.assertEqual(lib.leggi_impianto(file2).posta["server"], "smtp.esempio.org")
        self.assertEqual(lib.leggi_segreti(imp2)["POSTA_PASSWORD"], "di-questo-server")


class Elenco(Banco):
    def test_mostra_i_backup_con_il_nome_da_scrivere(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        nome = self.backup(imp)
        codice, testo = zitto(ripristino.elenca, imp)
        self.assertEqual(codice, 0, testo)
        self.assertIn(ripristino.nome_corto(nome), testo)
        self.assertIn("Il più recente è", testo)


class CopieDopoIlRipristino(Banco):
    def test_l_inventario_dice_con_che_cosa_e_stato_fatto(self):
        file, imp = self.server()
        self.installa_e_riempi(file, imp)
        lib.scrivi_json(imp.p("pacchetti.json"), {"identita": {"nome": "pacco.zip"}})
        nome = self.backup(imp)
        lavoro = finto.cartella_temporanea(self)
        self.assertIsNone(copie.apri(os.path.join(imp.copie["cartella"], nome), os.path.join(lavoro, "p"), CHIAVE))
        with tarfile.open(os.path.join(lavoro, "p")) as t:
            inv = json.load(t.extractfile("./inventario.json"))
            nomi = t.getnames()
        self.assertEqual(inv["formato"], 2)
        self.assertEqual(inv["stack"]["versione"], self.VERSIONE_DELLA_CONSOLE)
        self.assertEqual(sorted(inv["installati"]), ["identita", "ingresso"])
        self.assertEqual(inv["installati"]["identita"]["versione"], "2.0")
        self.assertEqual(inv["pacchetti"], {"identita": "pacco.zip"})
        for f in ("installati.json", "versioni.json", "pacchetti.json"):
            self.assertIn(f"./impianto/stato/{f}", nomi)

    def test_di_notte_su_un_server_senza_moduli_non_si_copia(self):
        file, imp = self.server()
        codice, testo = zitto(copie.fai_copia, imp, True)
        self.assertEqual(codice, 0)
        self.assertIn("non è ancora installato alcun modulo", testo)
        self.assertEqual(copie.copie_presenti(imp), [])
        self.assertEqual(zitto(copie.stato, imp)[0], 0, "il controllo del modulo non si lamenta di niente")


class Versioni(unittest.TestCase):
    def test_l_ordine_delle_versioni_della_console(self):
        v = ["2.0.0-alfa.9", "2.0.0-alfa.10", "2.0.0-alfa.23", "2.0.0-beta.1", "2.0.0-rc.1", "2.0.0", "2.1.0-alfa.1", "2.1.0"]
        self.assertEqual(sorted(v, key=ripristino.chiave_della_versione), v)


class Schede(unittest.TestCase):
    def errori(self, dato=None, azione=None, formato=9):
        m = finto.modulo("uno", formato=formato, stato="pronto", servizi={"file": "servizi/compose.yaml"},
                         dati=[dato] if dato else [],
                         azioni=[dict({"id": "fa", "nome": "Fa", "descrizione": "", "file": "azioni/fa.sh", "argomenti": []},
                                      **(azione or {}))])
        return [e for e in controlla.controlla_modulo("uno", m, {}, cartella_sul_disco=None)]

    def test_rimetti_c_e_dal_formato_9_e_va_con_esporta(self):
        base = {"nome": "db", "tipo": "database", "nota": "Serve.", "esporta": "copie/e.sh", "rimetti": "copie/r.sh"}
        self.assertEqual(self.errori(base), [])
        self.assertTrue(any("'rimetti' c'e' dal formato 9" in e for e in self.errori(base, formato=8)))
        senza = {"nome": "db", "tipo": "cartella", "nota": "Serve.", "percorso": "x", "rimetti": "copie/r.sh"}
        self.assertTrue(any("va insieme a 'esporta'" in e for e in self.errori(senza)))
        self.assertTrue(any("'rimetti'" in e for e in self.errori(dict(base, rimetti="../fuori.sh"))))

    def test_minuti_massimi(self):
        self.assertEqual(self.errori(azione={"minuti_massimi": 90}), [])
        for cattivo in (15, 91, "90", True):
            with self.subTest(cattivo=cattivo):
                self.assertTrue(any("minuti_massimi" in e for e in self.errori(azione={"minuti_massimi": cattivo})))
        self.assertTrue(any("c'e' dal formato 9" in e for e in self.errori(azione={"minuti_massimi": 30}, formato=8)))

    def test_le_schede_vere_sanno_rimettere_tutto_quello_che_esportano(self):
        s = controlla.carica(RADICE, [])
        self.assertEqual(s.errori, [])
        for mid in ("identita", "nucleo-tak", "portale", "rete-radio", "flussi", "ingresso"):
            m = s.moduli[mid]
            for d in m["dati"]:
                with self.subTest(modulo=mid, dato=d["nome"]):
                    self.assertTrue("percorso" in d or ("esporta" in d and "rimetti" in d))
        (rimetti,) = [a for a in s.moduli["copie"]["azioni"] if a["id"] == "rimetti"]
        self.assertEqual(rimetti["minuti_massimi"], 90)
        self.assertEqual([(c["id"], c["tipo"]) for c in rimetti["chiede"]], [("quale", "riga"), ("chiave", "password")])
        self.assertIn("conferma", rimetti)


class DallaConsole(unittest.TestCase):
    """Il pulsante vero, premuto dalla console vera: righe da tastiera, tempo lungo, chiave nascosta nel risultato."""

    def test_il_pulsante_rimetti_su_un_server_senza_moduli(self):
        import takit_console as c
        base = finto.cartella_temporanea(self)
        file = os.path.join(base, "impianto.json")
        d = {"formato": 1, "profilo": "centrale", "dominio": "lab.esempio.org", "radice": RADICE,
             "lavoro": os.path.join(base, "lavoro"), "segreti": os.path.join(base, "segreti.env"),
             "dati": os.path.join(base, "dati"), "copie": {"cartella": os.path.join(base, "copie")}}
        scrivi(file, json.dumps(d))
        scrivi(d["segreti"], f"COPIE_CHIAVE_CIFRATURA={CHIAVE}\n")
        os.makedirs(d["dati"])
        imp = lib.leggi_impianto(file)
        for x in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(imp.p(*x))
        self.assertEqual(zitto(copie.fai_copia, imp)[0], 0)
        visto = {}
        vero = c.lancia_e_segui

        def guarda(*a, **k):
            visto["attesa"] = k.get("attesa")
            return vero(*a, **k)
        with unittest.mock.patch.object(c, "lancia_e_segui", guarda):
            esito = c.esegui_lavoro(imp, {"tipo": "azione", "id": "00000000000000aa", "utente": "anna", "modulo": "copie",
                                          "azione": "rimetti", "campi": {"quale": "ultimo", "chiave": CHIAVE}})
        self.assertEqual(visto["attesa"], 90 * 60)
        self.assertEqual(esito["codice"], 2, esito["uscita"])
        self.assertIn("non contiene alcun modulo installato", esito["uscita"])
        self.assertNotIn(CHIAVE, esito["uscita"])
        elenco = c.esegui_lavoro(imp, {"tipo": "azione", "id": "00000000000000ab", "utente": "anna", "modulo": "copie",
                                       "azione": "elenco"})
        self.assertEqual(elenco["codice"], 0, elenco["uscita"])
        self.assertIn("Il più recente è", elenco["uscita"])


class ReteRadio(unittest.TestCase):
    """esporta.sh e rimetti.sh veri della rete radio, su un server finto dentro una cartella."""

    def test_la_rete_dei_gateway_torna_com_era_e_rilievo_e_luoghi_restano(self):
        radice = finto.cartella_temporanea(self)
        copia = finto.cartella_temporanea(self)
        for p, t in (("etc/mesh2tak-rete/chiavi/ponte-casa", "ssh-ed25519 AAAA casa\n"), ("etc/mesh2tak-rete/registro.json", '{"v":1}'),
                     ("var/lib/mesh2tak-rete/servizio/stato.json", "allora"),
                     ("var/lib/mesh2tak-rete/servizio/terreno/t.bin", "rilievo")):
            scrivi(os.path.join(radice, p), t)
        ambiente = dict(os.environ, TAKIT_COPIA_CARTELLA=copia, TAKIT_PROVA_RADICE=radice)
        esporta = os.path.join(RADICE, "moduli", "rete-radio", "azioni", "esporta.sh")
        rimetti = os.path.join(RADICE, "moduli", "rete-radio", "azioni", "rimetti.sh")
        r = subprocess.run(["bash", esporta], env=ambiente, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with tarfile.open(os.path.join(copia, "rete-radio.tar")) as t:
            self.assertFalse(any("terreno" in n for n in t.getnames()), "il rilievo non va nel backup")
        # dopo il backup: un gateway in piu', lo stato cambiato
        scrivi(os.path.join(radice, "etc/mesh2tak-rete/chiavi/ponte-nuovo"), "ssh-ed25519 BBBB\n")
        scrivi(os.path.join(radice, "var/lib/mesh2tak-rete/servizio/stato.json"), "adesso")
        r = subprocess.run(["bash", rimetti], env=ambiente, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 gateway", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(radice, "etc/mesh2tak-rete/chiavi/ponte-nuovo")))
        self.assertEqual(leggi(os.path.join(radice, "var/lib/mesh2tak-rete/servizio/stato.json")), "allora")
        self.assertEqual(leggi(os.path.join(radice, "var/lib/mesh2tak-rete/servizio/terreno/t.bin")), "rilievo")
        self.assertEqual(glob.glob(os.path.join(radice, "*", "*" + ripristino.PRIMA)) +
                         glob.glob(os.path.join(radice, "var", "lib", "*" + ripristino.PRIMA)), [])

    def test_un_archivio_con_altro_dentro_non_si_apre(self):
        radice = finto.cartella_temporanea(self)
        copia = finto.cartella_temporanea(self)
        scrivi(os.path.join(radice, "etc/mesh2tak-rete/registro.json"), "{}")
        scrivi(os.path.join(copia, "etc/passwd"), "intruso")
        subprocess.run(["tar", "-C", copia, "-cf", os.path.join(copia, "rete-radio.tar"), "etc/passwd"], check=True)
        r = subprocess.run(["bash", os.path.join(RADICE, "moduli", "rete-radio", "azioni", "rimetti.sh")],
                           env=dict(os.environ, TAKIT_COPIA_CARTELLA=copia, TAKIT_PROVA_RADICE=radice),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("contiene altri file", r.stdout)
        self.assertEqual(leggi(os.path.join(radice, "etc/mesh2tak-rete/registro.json")), "{}")


class RegistroDeiProgrammi(unittest.TestCase):
    def lancia(self, file, dati, copia):
        return subprocess.run(["bash", os.path.join(RADICE, "moduli", "nucleo-tak", "copie", file)],
                              env=dict(os.environ, TAKIT_COPIA_CARTELLA=copia, TAKIT_DATI=dati), capture_output=True, text=True)

    def test_si_salva_e_si_rimette_anche_quando_non_c_e(self):
        dati, copia = finto.cartella_temporanea(self), finto.cartella_temporanea(self)
        r = self.lancia("esporta-programmi.sh", dati, copia)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(os.listdir(copia), ["nessun-programma"])
        scrivi(os.path.join(dati, "nucleo-tak", "programmi", "flusso-prova"), "PROVA Squadra\nscrive\nflussi\n")
        r = self.lancia("rimetti-programmi.sh", dati, copia)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertFalse(os.path.exists(os.path.join(dati, "nucleo-tak", "programmi")), "nel backup non c'era nessun programma")
        copia2 = finto.cartella_temporanea(self)
        scrivi(os.path.join(dati, "nucleo-tak", "programmi", "flusso-prova"), "PROVA Squadra\nscrive\nflussi\n")
        scrivi(os.path.join(dati, "nucleo-tak", "programmi", "vecchio.tolto"), "1\n")
        self.assertEqual(self.lancia("esporta-programmi.sh", dati, copia2).returncode, 0)
        shutil.rmtree(os.path.join(dati, "nucleo-tak", "programmi"))
        r = self.lancia("rimetti-programmi.sh", dati, copia2)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("1 programmi", r.stdout)
        self.assertEqual(leggi(os.path.join(dati, "nucleo-tak", "programmi", "flusso-prova")), "PROVA Squadra\nscrive\nflussi\n")


def postgres():
    """I programmi di PostgreSQL, se ci sono: initdb, pg_ctl, psql, pg_dump."""
    for cartella in sorted(glob.glob("/usr/lib/postgresql/*/bin"), reverse=True) + [os.path.dirname(shutil.which("initdb") or "/x/x")]:
        if all(os.path.exists(os.path.join(cartella, p)) for p in ("initdb", "pg_ctl", "psql", "pg_dump", "pg_isready")):
            return cartella
    return ""


@unittest.skipUnless(postgres(), "PostgreSQL non c'e'")
@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "PostgreSQL non parte come amministratore")
class DatabaseVero(unittest.TestCase):
    """strumenti/rimetti-database.sh contro un PostgreSQL vero. Il "Docker" finto lancia i comandi qui, sul database
    di prova: "start" non fa niente, "exec CONTENITORE comando" lancia il comando."""

    @classmethod
    def setUpClass(cls):
        cls.bin = postgres()
        cls.base = tempfile.mkdtemp()
        cls.socket = os.path.join(cls.base, "s")
        os.makedirs(cls.socket)
        dati = os.path.join(cls.base, "pg")
        subprocess.run([os.path.join(cls.bin, "initdb"), "-D", dati, "-U", "postgres", "--auth=trust", "-E", "UTF8",
                        "--locale=C"], check=True, capture_output=True)
        subprocess.run([os.path.join(cls.bin, "pg_ctl"), "-D", dati, "-w", "-l", os.path.join(cls.base, "log"), "-o",
                        f"-k {cls.socket} -c listen_addresses=''", "start"], check=True, capture_output=True)
        cls.docker = os.path.join(cls.base, "docker")
        with open(cls.docker, "w") as f:
            f.write(f"""#!/bin/bash
export PATH={cls.bin}:$PATH PGHOST={cls.socket}
case "$1" in
  start) exit 0 ;;
  exec) shift; [ "$1" = "-i" ] && shift; shift; exec "$@" ;;
esac
exit 1
""")
        os.chmod(cls.docker, 0o755)

    @classmethod
    def tearDownClass(cls):
        subprocess.run([os.path.join(cls.bin, "pg_ctl"), "-D", os.path.join(cls.base, "pg"), "-m", "immediate", "stop"],
                       capture_output=True)
        shutil.rmtree(cls.base, ignore_errors=True)

    def sql(self, db, comando, utente="postgres"):
        r = subprocess.run([os.path.join(self.bin, "psql"), "-h", self.socket, "-U", utente, "-d", db, "-qtAX",
                            "-v", "ON_ERROR_STOP=1", "-c", comando], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def rimetti(self, contenitore, utente, nome, file):
        return subprocess.run(["bash", "-c", f'source {RADICE}/strumenti/rimetti-database.sh; '
                                             f'rimetti_il_database {contenitore} {utente} {nome} "{file}" prova'],
                              env=dict(os.environ, TAKIT_DOCKER=self.docker, TAKIT_ATTESA_DATABASE="3"),
                              capture_output=True, text=True)

    def prepara(self, nome, proprietario):
        self.sql("postgres", f"DROP DATABASE IF EXISTS {nome}")
        self.sql("postgres", f"DROP ROLE IF EXISTS {proprietario}")
        self.sql("postgres", f"CREATE ROLE {proprietario} LOGIN")
        self.sql("postgres", f"CREATE DATABASE {nome} OWNER {proprietario}")
        self.sql(nome, "CREATE TABLE utenti (nome text PRIMARY KEY); INSERT INTO utenti VALUES ('anna')", utente=proprietario)
        file = os.path.join(finto.cartella_temporanea(self), "dump.sql")
        with open(file, "w") as f:
            subprocess.run([os.path.join(self.bin, "pg_dump"), "-h", self.socket, "-U", "postgres", nome], stdout=f, check=True)
        self.sql(nome, "INSERT INTO utenti VALUES ('bruno'); CREATE TABLE in_piu (x int)", utente=proprietario)
        return file

    def test_il_database_torna_com_era_con_il_suo_proprietario(self):
        file = self.prepara("cot", "martiuser")
        r = self.rimetti("db-finto", "postgres", "cot", file)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("✔ database di prova rimesso", r.stdout)
        self.assertEqual(self.sql("cot", "SELECT string_agg(nome, ',') FROM utenti"), "anna")
        self.assertEqual(self.sql("cot", "SELECT count(*) FROM pg_tables WHERE tablename = 'in_piu'"), "0")
        self.assertEqual(self.sql("postgres", "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = 'cot'"), "martiuser")
        self.assertEqual(self.sql("cot", "SELECT tableowner FROM pg_tables WHERE tablename = 'utenti'"), "martiuser")
        self.assertEqual(self.sql("postgres", "SELECT string_agg(datname, ',') FROM pg_database WHERE datname LIKE 'cot%'"), "cot")

    def test_un_file_rovinato_lascia_il_database_di_prima(self):
        file = self.prepara("portale", "takportal")
        with open(file, "a") as f:
            f.write("\nQUESTA NON E' UNA RIGA SQL;\n")
        r = self.rimetti("db-finto", "postgres", "portale", file)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("il database di prima è rimasto com'era", r.stdout)
        self.assertEqual(self.sql("portale", "SELECT string_agg(nome, ',' ORDER BY nome) FROM utenti"), "anna,bruno")
        self.assertEqual(self.sql("postgres", "SELECT string_agg(datname, ',') FROM pg_database WHERE datname LIKE 'portale%'"),
                         "portale")

    def test_un_file_che_manca(self):
        r = self.rimetti("db-finto", "postgres", "cot", "/non/c/e.sql")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nel backup manca", r.stdout)


if __name__ == "__main__":
    unittest.main()
