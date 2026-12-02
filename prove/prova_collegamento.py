"""strumenti/collegamento.py: come la macchina e' collegata a internet, e se da internet la si raggiunge (2/12/2026).
Il giudizio si prova sui fatti, dati a mano: la rete vera la guarda la prova di installazione su GitHub."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))

import collegamento  # noqa: E402

ADESSO = 1_800_000_000
NOMI = ("lab.takit.org", "admin.lab.takit.org", "takserver.lab.takit.org")


def fatti(**cambia):
    """Un server in un centro dati con l'indirizzo pubblico sulla sua scheda, tutto a posto: come il laboratorio."""
    f = {"indirizzi": ["203.0.113.7"], "router": "172.31.1.1", "fuori": "203.0.113.7", "centro_dati": True,
         "nomi": {n: ["203.0.113.7"] for n in NOMI}, "porte": [8089, 8443, 8446], "certificati": "pubblici",
         "certificato": {"c_e": True, "riconosciuto": True, "scade": ADESSO + 60 * 86400}, "dominio": "lab.takit.org",
         "adesso": ADESSO}
    f.update(cambia)
    return f


class IlGiudizio(unittest.TestCase):
    def giudica(self, **cambia):
        g = collegamento.giudica(fatti(**cambia))
        return g, "\n".join(g["breve"])

    def test_un_server_con_l_indirizzo_pubblico_suo(self):
        g, breve = self.giudica()
        self.assertEqual((g["rete"], g["raggiungibile"]), ("pubblica", True))
        self.assertTrue(breve.startswith("✔ Questa macchina è raggiungibile da internet: ha un indirizzo pubblico suo (203.0.113.7)"))
        self.assertIn("Il modulo Collegamento non serve.", breve)
        self.assertIn("(8089, 8443, 8446) da qui dentro non si possono provare", breve)
        self.assertIn("  certificato pubblico: c'è, vale fino al ", "\n".join(g["righe"]))

    def test_un_centro_dati_che_gira_l_indirizzo(self):
        g, breve = self.giudica(indirizzi=["10.0.0.5"], router="10.0.0.1")
        self.assertEqual((g["rete"], g["raggiungibile"]), ("fornitore", True))
        self.assertIn("è in un centro dati, che le gira un indirizzo pubblico (203.0.113.7)", breve)

    def test_dietro_il_router_di_casa(self):
        g, breve = self.giudica(indirizzi=["192.168.1.20"], router="192.168.1.1", centro_dati=False,
                                certificato={"c_e": False, "riconosciuto": False, "scade": 0})
        self.assertEqual((g["rete"], g["raggiungibile"]), ("router", False))
        self.assertTrue(breve.startswith("! Questa macchina sta dietro un router (su internet esce come 203.0.113.7, "
                                         "ma i suoi indirizzi sono 192.168.1.20)"))
        self.assertIn("si possono aprire le porte sul router", breve)
        self.assertNotIn("✔", breve)

    def test_dietro_la_rete_di_un_operatore_le_porte_non_si_aprono(self):
        # Starlink e molte reti cellulari: l'indirizzo che la macchina (o il suo router) riceve e' nello spazio 100.64/10
        for dove in ({"indirizzi": ["100.72.14.3"], "router": "100.64.0.1"},
                     {"indirizzi": ["192.168.1.20"], "router": "100.64.0.1"}):
            g, breve = self.giudica(centro_dati=False, **dove)
            self.assertEqual((g["rete"], g["raggiungibile"]), ("operatore", False), dove)
            self.assertIn("aprire le porte non si può", breve)
            self.assertNotIn("sul router", breve)

    def test_senza_internet_non_giudica(self):
        g, breve = self.giudica(fuori="", nomi={n: None for n in NOMI})
        self.assertEqual((g["rete"], g["raggiungibile"]), ("niente", False))
        self.assertIn("non esce su internet: non posso dire", breve)
        self.assertNotIn("da qui dentro non si possono provare", breve)

    def test_un_indirizzo_pubblico_non_basta_se_i_nomi_non_portano_li(self):
        nomi = {NOMI[0]: ["203.0.113.7"], NOMI[1]: [], NOMI[2]: ["198.51.100.9"]}
        g, breve = self.giudica(nomi=nomi)
        self.assertFalse(g["raggiungibile"])
        self.assertIn("dei suoi 3 nomi 1 non esistono su internet e 1 portano a un altro indirizzo", breve)
        dettagli = "\n".join(g["righe"])
        self.assertIn("nomi che portano qui: 1 su 3; non esistono su internet: admin.lab.takit.org", dettagli)
        self.assertIn("portano altrove: takserver.lab.takit.org → 198.51.100.9", dettagli)

    def test_senza_certificato_pubblico_non_e_ancora_provato(self):
        for cert in ({"c_e": False, "riconosciuto": False, "scade": 0},
                     {"c_e": True, "riconosciuto": True, "scade": ADESSO - 5}):          # scaduto
            g, breve = self.giudica(certificato=cert)
            self.assertFalse(g["raggiungibile"])
            self.assertIn("il certificato pubblico non c'è ancora", breve)
            self.assertIn("le porte 80 e 443", breve)

    def test_i_certificati_interni_non_valgono_come_prova(self):
        # nella prova automatica la macchina si fida dei suoi certificati interni: non devono passare per pubblici
        g, breve = self.giudica(certificati="interni")
        self.assertFalse(g["raggiungibile"])
        self.assertIn("certificati: interni", "\n".join(g["righe"]))

    def test_i_tipi_di_indirizzo(self):
        self.assertEqual([collegamento.tipo_di(i) for i in ("203.0.113.7", "8.8.8.8", "192.168.1.1", "10.1.2.3",
                                                            "100.64.0.1", "100.127.255.254", "100.128.0.1", "ciao")],
                         ["privato", "pubblico", "privato", "privato", "operatore", "operatore", "pubblico", ""])


class IlComando(unittest.TestCase):
    def test_stampa_dettagli_e_in_breve_e_non_fallisce_mai_per_quello_che_vede(self):
        with tempfile.TemporaryDirectory() as dove:
            imp = {"formato": 1, "profilo": "centrale", "dominio": "lab.takit.org", "radice": RADICE,
                   "lavoro": dove, "segreti": os.path.join(dove, "s"), "dati": dove, "motore": dove, "accesso": dove}
            with open(os.path.join(dove, "impianto.json"), "w") as f:
                json.dump(imp, f)
            with open(os.path.join(dove, "fatti.json"), "w") as f:
                json.dump(fatti(indirizzi=["192.168.1.20"], centro_dati=False), f)
            r = subprocess.run([sys.executable, os.path.join(RADICE, "strumenti", "collegamento.py"), "guarda",
                                "--impianto", os.path.join(dove, "impianto.json")], capture_output=True, text=True,
                               env=dict(os.environ, TAKIT_FATTI_DI_PROVA=os.path.join(dove, "fatti.json")))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("== Collegamento a internet\n"))
        self.assertIn("\n== In breve\n! Questa macchina sta dietro un router", r.stdout)

    def test_il_pulsante_della_pagina_sistema(self):
        with open(os.path.join(RADICE, "moduli", "sistema", "modulo.json"), encoding="utf-8") as f:
            azioni = {a["id"]: a for a in json.load(f)["azioni"]}
        self.assertEqual(azioni["collegamento"]["file"], "azioni/collegamento.sh")
        with open(os.path.join(RADICE, "moduli", "sistema", "azioni", "collegamento.sh"), encoding="utf-8") as f:
            self.assertIn('strumenti/collegamento.py" guarda --impianto "$TAKIT_IMPIANTO"', f.read())


if __name__ == "__main__":
    unittest.main()
