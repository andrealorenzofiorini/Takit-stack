"""Dopo un aggiornamento dello stack (alfa.39): chi lavora per la console, ripartito con il codice nuovo, rifa' da solo
l'installazione dei moduli cambiati, in ordine di accensione, e poi il controllo degli aggiornamenti.

Andrea, 24/11/2026: "l'aggiornamento delle installazioni deve partire in automatico dopo un aggiornamento dello stack"."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, QUI)

import piano  # noqa: E402
import takit_console as c  # noqa: E402
from impianto import impronte_dei_servizi, leggi_impianto, leggi_json, moduli_in_uso, scrivi_json  # noqa: E402


class Banco(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.file = os.path.join(self.t, "impianto.json")
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"formato": 1, "profilo": "centrale", "dominio": "esempio.it", "estensioni": [], "radice": RADICE,
                       "lavoro": os.path.join(self.t, "lavoro"), "segreti": os.path.join(self.t, "segreti.env"),
                       "dati": os.path.join(self.t, "dati"), "docker": "/bin/true", "github": "http://127.0.0.1:19"}, f)
        self.imp = leggi_impianto(self.file)
        for d in (c.LAVORI, c.TMP, c.ESITI):
            os.makedirs(self.imp.p(*d), exist_ok=True)
        os.makedirs(os.path.dirname(self.imp.p(*c.STATO)), exist_ok=True)
        self.s = c.carica_stack(self.imp)
        self.assertEqual(self.s.errori, [])

    def installati(self, **voci):
        """{modulo: "cambiato" | "uguale" | "spento"}: com'era il modulo quando e' stato installato l'ultima volta."""
        d = {}
        for mid, come in voci.items():
            impronte = impronte_dei_servizi(self.s.cartella_di[mid])
            self.assertTrue(impronte, mid)
            if come in ("cambiato", "spento"):
                # un file di servizi/ che la versione nuova ha tolto: l'installazione di adesso non e' piu' quella
                impronte = dict(impronte, **{"tolto-dalla-versione-nuova.sh": "0" * 64})
            d[mid] = {"quando": 1795000000, "acceso": come != "spento", "servizi": impronte}
        scrivi_json(self.imp.p("installati.json"), d)

    def gia_visto(self, versione):
        with open(self.imp.p(*c.STACK_AL_LAVORO), "w", encoding="utf-8") as f:
            f.write(versione + "\n")

    def visto(self):
        with open(self.imp.p(*c.STACK_AL_LAVORO), encoding="utf-8") as f:
            return f.read().strip()

    def in_coda(self):
        return [c.leggi_lavoro(self.imp.p(*c.LAVORI, n)) for n in sorted(os.listdir(self.imp.p(*c.LAVORI)))]


class Annota(Banco):
    def test_la_prima_volta_annota_soltanto_la_versione(self):
        # il primo avvio di questo codice (l'aggiornamento alla alfa.39, o un server appena installato): non sa se lo stack
        # e' cambiato, e non rifa' niente
        self.installati(ingresso="cambiato")
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "aaaaaaa"), [])
        self.assertEqual(self.in_coda(), [])
        self.assertEqual(self.visto(), "aaaaaaa")

    def test_con_la_stessa_versione_non_fa_niente(self):
        self.installati(ingresso="cambiato")
        self.gia_visto("aaaaaaa")
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "aaaaaaa"), [])
        self.assertEqual(self.in_coda(), [])

    def test_se_la_versione_non_si_sa_non_fa_niente(self):
        self.installati(ingresso="cambiato")
        self.gia_visto("aaaaaaa")
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, ""), [])       # lo stack non viene da git
        self.assertEqual(self.in_coda(), [])
        self.assertEqual(self.visto(), "aaaaaaa")


class RifaDaSolo(Banco):
    def test_rifa_in_ordine_le_installazioni_cambiate_e_poi_controlla_gli_aggiornamenti(self):
        self.gia_visto("aaaaaaa")
        self.installati(**{"nucleo-tak": "cambiato", "ingresso": "cambiato", "identita": "uguale", "portale": "spento"})
        fatti = c.dopo_l_aggiornamento(self.imp, "bbbbbbb")
        ordine = piano.ordine(moduli_in_uso(self.s, self.imp), self.s.moduli)
        self.assertEqual(fatti, [m for m in ordine if m in ("ingresso", "nucleo-tak")])
        self.assertEqual(fatti, ["ingresso", "nucleo-tak"])                      # l'ingresso prima del TAK Server
        primo, *coda = self.in_coda()
        self.assertEqual(primo, {"tipo": "stato"})                       # prima lo stato: la pagina lo vede subito
        self.assertEqual([(x["modulo"], x["azione"]) for x in coda],
                         [("ingresso", "sistema-installa"), ("nucleo-tak", "sistema-installa"), ("sistema", "aggiornamenti")])
        self.assertTrue(all(x["utente"] == c.UTENTE_DOPO_L_AGGIORNAMENTO and c.lavoro_valido(x) for x in coda))
        self.assertEqual(self.visto(), "bbbbbbb")
        # ripartendo ancora con la stessa versione non si rifa' niente
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "bbbbbbb"), [])
        self.assertEqual(len(self.in_coda()), 4)

    def test_la_richiesta_di_stato_lasciata_prima_di_ripartire_non_si_ripete(self):
        self.gia_visto("aaaaaaa")
        self.installati(ingresso="cambiato")
        c.metti_in_coda(self.imp, {"tipo": "stato"})                    # la lascia chi lavora, dalla console, prima di ripartire
        c.dopo_l_aggiornamento(self.imp, "bbbbbbb")
        self.assertEqual([x.get("azione", x["tipo"]) for x in self.in_coda()], ["stato", "sistema-installa", "aggiornamenti"])

    def test_senza_installazioni_cambiate_controlla_soltanto_gli_aggiornamenti(self):
        # anche quando l'aggiornamento non cambia nessuna installazione: le versioni nuove dei moduli trovate prima si
        # ricontrollano con i controlli nuovi (il 24/11 in laboratorio erano rimaste "da controllare")
        self.gia_visto("aaaaaaa")
        self.installati(ingresso="uguale", identita="uguale")
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "bbbbbbb"), [])
        self.assertEqual([(x["modulo"], x["azione"]) for x in self.in_coda()], [("sistema", "aggiornamenti")])

    def test_la_coda_tiene_l_ordine_anche_nello_stesso_millesimo_di_secondo(self):
        with mock.patch.object(c.time, "time", return_value=1795000000.0):
            for i in range(40):
                c.metti_in_coda(self.imp, {"tipo": "azione", "id": f"{i:016x}", "utente": "prova", "modulo": "sistema",
                                           "azione": "aggiornamenti"})
        self.assertEqual([x["id"] for x in self.in_coda()], [f"{i:016x}" for i in range(40)])

    def test_lo_stato_dice_quali_installazioni_si_stanno_rifacendo(self):
        self.gia_visto("aaaaaaa")
        self.installati(**{"nucleo-tak": "cambiato", "ingresso": "cambiato"})
        c.metti_in_coda(self.imp, {"tipo": "azione", "id": "0123456789abcdef", "utente": "andrea", "modulo": "identita",
                                   "azione": "sistema-installa"})                   # premuto da una persona: non conta
        c.dopo_l_aggiornamento(self.imp, "bbbbbbb")
        self.assertEqual(c.rifatti_da_soli(self.imp), ["ingresso", "nucleo-tak"])
        with mock.patch.object(c, "genera_stato", return_value={"moduli": []}):
            self.assertEqual(c.scrivi_stato(self.imp)["rifa_da_solo"], ["ingresso", "nucleo-tak"])
        self.assertEqual(leggi_json(self.imp.p(*c.STATO))["rifa_da_solo"], ["ingresso", "nucleo-tak"])


class RileggeGliIndirizzi(Banco):
    """(12/12/2026) I file del login li riscrive aggiorna.sh; quello dell'ingresso no. Se la versione nuova lo
    scriverebbe diverso (per esempio perche' pubblica i caratteri del login), lo stack rilegge gli indirizzi da solo."""

    def setUp(self):
        super().setUp()
        self.motore_dir = os.path.join(self.t, "motore")
        os.makedirs(self.motore_dir)
        self.imp.motore = self.motore_dir
        import motore
        self.motore = motore

    def scritto_dalla_versione(self, uguale):
        solo = set(leggi_json(self.imp.p("installati.json"))) | {
            x for x in moduli_in_uso(self.s, self.imp) if self.s.moduli[x]["origine"]["uso"] == "interno"}
        testo = self.motore.caddyfile(self.s, self.imp, solo)[0]
        with open(os.path.join(self.motore_dir, "Caddyfile"), "w", encoding="utf-8") as f:
            f.write(testo if uguale else testo.replace("*.woff2", ""))

    def coda(self):
        return [(x["modulo"], x["azione"]) for x in self.in_coda() if x.get("tipo") == "azione"]

    def test_se_il_file_dell_ingresso_cambia_lo_rilegge_dopo_le_installazioni(self):
        self.gia_visto("aaaaaaa")
        self.installati(ingresso="uguale", identita="cambiato")
        self.scritto_dalla_versione(uguale=False)
        self.assertEqual(c.dopo_l_aggiornamento(self.imp, "bbbbbbb"), ["identita"])
        self.assertEqual(self.coda(), [("identita", "sistema-installa"), ("sistema", "rileggi-indirizzi"),
                                       ("sistema", "aggiornamenti")])
        rilegge = [x for x in self.in_coda() if x.get("azione") == "rileggi-indirizzi"][0]
        self.assertEqual(rilegge["utente"], c.UTENTE_DOPO_L_AGGIORNAMENTO)
        self.assertTrue(c.lavoro_valido(rilegge))

    def test_se_il_file_e_uguale_non_fa_ripartire_niente(self):
        self.gia_visto("aaaaaaa")
        self.installati(ingresso="uguale")
        self.scritto_dalla_versione(uguale=True)
        c.dopo_l_aggiornamento(self.imp, "bbbbbbb")
        self.assertEqual(self.coda(), [("sistema", "aggiornamenti")])

    def test_se_l_ingresso_si_rifa_da_solo_ci_pensa_la_sua_installazione(self):
        self.gia_visto("aaaaaaa")
        self.installati(ingresso="cambiato")
        self.scritto_dalla_versione(uguale=False)
        c.dopo_l_aggiornamento(self.imp, "bbbbbbb")
        self.assertEqual(self.coda(), [("ingresso", "sistema-installa"), ("sistema", "aggiornamenti")])

    def test_senza_ingresso_o_senza_il_suo_file_non_fa_niente(self):
        self.gia_visto("aaaaaaa")
        self.installati(identita="uguale")
        self.scritto_dalla_versione(uguale=False)
        c.dopo_l_aggiornamento(self.imp, "bbbbbbb")                     # l'ingresso non c'e'
        self.assertEqual(self.coda(), [("sistema", "aggiornamenti")])
        os.remove(os.path.join(self.motore_dir, "Caddyfile"))
        self.installati(ingresso="uguale")
        self.assertFalse(c.rileggi_se_cambiati(self.imp, self.s, leggi_json(self.imp.p("installati.json")), []))

    def test_un_guasto_nel_confronto_non_ferma_chi_lavora(self):
        self.installati(ingresso="uguale")
        self.scritto_dalla_versione(uguale=False)
        with mock.patch.object(self.motore, "caddyfile", side_effect=RuntimeError("rotto")):
            self.assertFalse(c.rileggi_se_cambiati(self.imp, self.s, leggi_json(self.imp.p("installati.json")), []))
        self.assertEqual(self.coda(), [])


class ChiLavora(Banco):
    def test_appena_ripartito_con_una_versione_nuova_le_esegue_una_dopo_l_altra(self):
        self.gia_visto("0000000")                     # la versione di prima: quella del repository e' un'altra
        self.assertNotEqual(c.macchina.versione_dello_stack(RADICE), "0000000")
        self.installati(**{"nucleo-tak": "cambiato", "ingresso": "cambiato", "identita": "uguale"})
        fatti, visti = [], []

        def esegui(imp, lavoro):
            if lavoro.get("tipo") == "azione":
                fatti.append((lavoro["modulo"], lavoro["azione"], lavoro["utente"]))
                visti.append(list((leggi_json(imp.p(*c.STATO)) or {}).get("rifa_da_solo") or []))
            return None

        with mock.patch.object(c, "esegui_lavoro", side_effect=esegui), \
                mock.patch.object(c, "genera_stato", return_value={"moduli": []}):
            c.cmd_lavora(self.imp)
        dopo = c.UTENTE_DOPO_L_AGGIORNAMENTO
        self.assertEqual(fatti, [("ingresso", "sistema-installa", dopo), ("nucleo-tak", "sistema-installa", dopo),
                                 ("sistema", "aggiornamenti", dopo)])
        # mentre si rifanno, la pagina sa quali sono (la prima la vede gia' nello stato scritto prima di partire)
        self.assertEqual(visti[:2], [["ingresso", "nucleo-tak"], ["nucleo-tak"]])
        self.assertEqual(leggi_json(self.imp.p(*c.STATO))["rifa_da_solo"], [])
        self.assertEqual(self.visto(), c.macchina.versione_dello_stack(RADICE))


class Pagina(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            self.t = f.read()

    def test_prima_di_aggiornare_lo_stack_dice_che_cosa_si_rifara_senza_promettere_quello_che_non_sa(self):
        riga = self.t[self.t.index("if(stato.stack&&stato.stack.nuove>0)"):self.t.index("const inCoda=new Set(")]
        self.assertIn("\" e poi ripete automaticamente l'installazione di \"+eNomi(cambiano.map(m=>m.nome))", riga)
        # quello che dice il controllo del mattino puo' essere vecchio: niente "i moduli non vengono toccati", e la
        # domanda sul TAK Server la fa il pulsante, guardando al momento (prova_misure, AggiornaLoStack)
        self.assertNotIn("moduli e dati non vengono toccati", riga)
        self.assertNotIn("conferma", riga.split("*/")[1])
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "aggiorna-stack.sh"), encoding="utf-8") as f:
            self.assertIn('rev-parse "$verso:moduli/nucleo-tak/servizi"', f.read())

    def test_mentre_si_rifanno_da_sole_non_chiede_di_premere(self):
        self.assertIn("const inCoda=new Set(stato.rifa_da_solo||[]), siRifanno=stato.moduli.filter(m=>daRifare(m)&&inCoda.has(m.id));", self.t)
        self.assertIn('cose.push({tipo:"neutro",titolo:"Reinstallazione automatica di "+eNomi(siRifanno.map(m=>m.nome)),', self.t)
        # quella che resta da rifare senza essere in coda e' un problema: avviso, con il pulsante
        self.assertIn("for(const m of stato.moduli.filter(x=>daRifare(x)&&!inCoda.has(x.id)))cose.push({tipo:\"avviso\"", self.t)
        self.assertIn('if(daRifare(m))cosaDaFare(k,(stato.rifa_da_solo||[]).includes(m.id)', self.t)
        self.assertIn('u==="takit-dopo-aggiornamento"?"lo stack, automaticamente"', self.t)
        self.assertIn('const eNomi=n=>n.length<2?n.join(""):n.slice(0,-1).join(", ")+" e "+n[n.length-1];', self.t)


class Messaggi(unittest.TestCase):
    def test_il_risultato_di_aggiorna_lo_stack_non_chiede_piu_di_premere(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "aggiorna-stack.sh"), encoding="utf-8") as f:
            t = f.read()
        self.assertIn("La console ne ripete automaticamente l'installazione, una dopo l'altra, appena riavviata", t)
        self.assertNotIn("Premi \\\"Aggiorna l'installazione\\\" per ognuno", t)
        self.assertIn('installati[mid].get("acceso")', t)                  # quelli spenti si rifanno quando si riaccendono
        with open(os.path.join(RADICE, "aggiorna.sh"), encoding="utf-8") as f:
            a = f.read()
        self.assertIn("systemctl start --no-block takit-console-lavori.service", a)
        self.assertIn("la console ne ripete automaticamente l'installazione subito dopo", a)


if __name__ == "__main__":
    unittest.main()
