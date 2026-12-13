"""Il marchio dello stack nella pagina del login (alfa.46).

I file stanno nella cartella "marca". L'ingresso li pubblica sotto l'indirizzo del login; il motore scrive per
Authentik un file a parte che gli da' nome, logo, iconcina, sfondo, colori e la figura di ogni applicazione."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, os.path.join(RADICE, "strumenti"))
sys.path.insert(0, QUI)

import controlla  # noqa: E402
import impianto as lib  # noqa: E402
import motore  # noqa: E402

sys.path.insert(0, os.path.join(RADICE, "console"))
from takit_console import CARATTERI as CARATTERI_DELLA_CONSOLE  # noqa: E402
from prova_motore import Banco  # noqa: E402

CSS = ':root {\n    --ak-accent: #ff7a1a;\n}\nhtml[data-theme="dark"] {\n    --x: "a";\n}\n'


class NelLogin(Banco):
    def banco(self, con_il_marchio=True, icone=("console",)):
        self.docker_finto()
        imp = self.prepara()
        os.makedirs(os.path.dirname(imp.segreti), exist_ok=True)
        with open(imp.segreti, "w") as f:
            f.write("IDENTITA_DATO=dato-dall-amministratore\n")
        if con_il_marchio:
            cartella = os.path.join(imp.radice, "marca")
            os.makedirs(os.path.join(cartella, "icone"))
            for nome in motore.FILE_DEL_MARCHIO:
                with open(os.path.join(cartella, nome), "w") as f:
                    f.write(CSS if nome.endswith(".css") else "<svg/>")
            for nome in icone:
                with open(os.path.join(cartella, "icone", nome + ".svg"), "w") as f:
                    f.write("<svg/>")
        return imp

    def letto(self, nome):
        with open(os.path.join(self.esce, nome), encoding="utf-8") as f:
            return f.read()

    def marca(self):
        return self.letto(os.path.join("login", motore.FILE_MARCA))

    def test_il_login_riceve_nome_logo_sfondo_e_colori(self):
        self.banco()
        self.assertEqual(self.lancia("prepara")[0], 0)
        testo = self.marca()
        marchio = testo[testo.index("model: authentik_brands.brand"):].split("  - model:")[0]
        # Si cambia il marchio che Authentik ha gia': se non c'e' la voce si salta (non se ne crea uno a meta'), e la
        # voce "default" non si scrive: e' l'unica che il controllo di Authentik sul marchio guarda.
        self.assertIn("conditions:\n      - !Find [authentik_brands.brand, [domain, authentik-default]]\n"
                      "    identifiers:\n      domain: authentik-default\n", marchio)
        self.assertNotIn("default:", marchio)
        self.assertNotIn("state:", marchio)
        self.assertIn('branding_title: "takit"', marchio)
        # indirizzi interi, https: Authentik li prende cosi' come sono; %(theme)s diventa light o dark
        self.assertIn('branding_logo: "https://accedi.esempio.org/takit-marca/logo-%(theme)s.svg"', marchio)
        self.assertIn('branding_favicon: "https://accedi.esempio.org/takit-marca/favicon.png"', marchio)
        self.assertIn('branding_default_flow_background: "https://accedi.esempio.org/takit-marca/sfondo-accesso.svg"', marchio)
        self.assertIn("attributes:\n        settings:\n          theme:\n            base: dark", marchio)
        # i colori stanno su una riga sola, tra virgolette: a capo e virgolette del file non rompono lo YAML
        riga = next(x for x in marchio.splitlines() if "branding_custom_css" in x)
        self.assertEqual(riga, '      branding_custom_css: ' + motore.json.dumps(CSS))
        self.assertIn("path: default/default-brand.yaml\n      required: false", testo)
        self.assertEqual(os.stat(os.path.join(self.esce, "login", motore.FILE_MARCA)).st_mode & 0o777, 0o644)
        # sta in un file suo: quello delle pagine protette non cambia
        self.assertNotIn("meta_icon", self.letto(os.path.join("login", motore.FILE_LOGIN)))
        self.assertNotIn("brand", self.letto(os.path.join("login", motore.FILE_LOGIN)))

    def test_ogni_applicazione_riceve_la_sua_figura(self):
        self.banco()
        with mock.patch.dict(motore.ICONE_DELLE_PAGINE, {"pannello": "console"}):
            self.assertEqual(self.lancia("prepara")[0], 0)
        testo = self.marca()
        # prima le applicazioni (l'altro file), poi le figure; e solo se l'applicazione c'e'
        prima = testo.index("path: takit/takit-pagine-protette.yaml\n      required: false")
        figura = testo.index("model: authentik_core.application")
        self.assertLess(prima, figura)
        self.assertIn('    conditions:\n      - !Find [authentik_core.application, [slug, "takit-pannello-admin"]]\n'
                      '    identifiers:\n      slug: "takit-pannello-admin"\n'
                      '    attrs:\n      meta_icon: "https://accedi.esempio.org/takit-marca/icone/console.svg"\n', testo)
        self.assertEqual(testo.count("model: authentik_core.application"), 1)

    def test_senza_la_figura_l_applicazione_resta_com_e(self):
        self.banco(icone=())
        with mock.patch.dict(motore.ICONE_DELLE_PAGINE, {"pannello": "console"}):
            self.assertEqual(self.lancia("prepara")[0], 0)
        testo = self.marca()
        self.assertNotIn("authentik_core.application", testo)
        self.assertNotIn(motore.FILE_LOGIN, testo)
        self.assertIn("model: authentik_brands.brand", testo)

    def test_l_ingresso_pubblica_le_figure_sotto_l_indirizzo_del_login(self):
        self.banco()
        self.assertEqual(self.lancia("prepara")[0], 0)
        blocco = self.letto("Caddyfile").split("accedi.esempio.org {\n")[1].split("\n}\n")[0]
        self.assertEqual(blocco.splitlines(), [
            "\thandle_path /takit-marca/* {",
            "\t\troot * /srv/takit-marca",
            "\t\t@altro not path *.svg *.png *.woff2",
            "\t\trespond @altro 404",
            "\t\t@carattere path *.woff2",
            "\t\theader @carattere Content-Type font/woff2",
            '\t\theader Cache-Control "public, max-age=3600"',
            "\t\theader X-Content-Type-Options nosniff",
            "\t\theader Content-Security-Policy \"default-src 'none'; style-src 'unsafe-inline'; sandbox\"",
            "\t\tfile_server",
            "\t}",
            "\thandle {",
            "\t\treverse_proxy 127.0.0.1:9000",
            "\t}"])
        # le altre pagine non cambiano
        self.assertNotIn("takit-marca", self.letto("Caddyfile").split("admin.esempio.org {")[1])

    def test_senza_la_cartella_tutto_resta_come_lo_fa_authentik(self):
        self.banco(con_il_marchio=False)
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertIn("accedi.esempio.org {\n\treverse_proxy 127.0.0.1:9000\n}", self.letto("Caddyfile"))
        self.assertFalse(os.path.exists(os.path.join(self.esce, "login", motore.FILE_MARCA)))

    def test_con_un_pezzo_mancante_il_marchio_non_si_applica(self):
        imp = self.banco()
        os.remove(os.path.join(imp.radice, "marca", "logo-light.svg"))
        self.assertIsNone(motore.marchio(imp))
        self.assertEqual(self.lancia("prepara")[0], 0)
        self.assertNotIn("takit-marca", self.letto("Caddyfile"))

    def test_un_aggiornamento_dello_stack_scrive_il_file_del_marchio(self):
        self.banco()
        for mid in ("ingresso", "identita"):
            self.assertEqual(self.fai(mid, "installa")[0], 0, mid)
        os.remove(os.path.join(self.esce, "login", motore.FILE_MARCA))          # come su un server di prima
        codice, uscita = self.lancia("sistema")
        self.assertEqual(codice, 0, uscita)
        self.assertIn("model: authentik_brands.brand", self.marca())

    def test_un_file_uguale_non_si_riscrive(self):
        imp = self.banco()
        self.assertEqual(self.lancia("prepara")[0], 0)
        percorso = os.path.join(self.esce, "login", motore.FILE_MARCA)
        os.utime(percorso, (1000, 1000))
        s = lib.carica_stack(imp)
        motore.scrivi_il_login(s, imp, self.esce)
        self.assertEqual(os.stat(percorso).st_mtime, 1000)       # Authentik non lo rilegge per niente
        with open(os.path.join(imp.radice, "marca", "authentik-custom.css"), "a") as f:
            f.write("/* nuovo */\n")
        motore.scrivi_il_login(s, imp, self.esce)
        self.assertNotEqual(os.stat(percorso).st_mtime, 1000)
        self.assertIn("/* nuovo */", self.marca())


class FileVeri(unittest.TestCase):
    """La cartella "marca" di questo repository e le schede vere."""

    def setUp(self):
        self.cartella = os.path.join(RADICE, "marca")

    def test_ci_sono_tutti_i_pezzi(self):
        for nome in motore.FILE_DEL_MARCHIO:
            self.assertTrue(os.path.isfile(os.path.join(self.cartella, nome)), nome)

    def test_ogni_pagina_con_una_figura_e_di_un_modulo_vero_e_la_figura_c_e(self):
        s = controlla.carica(RADICE)
        self.assertEqual(s.errori, [])
        for mid, figura in motore.ICONE_DELLE_PAGINE.items():
            self.assertIn(mid, s.moduli)
            self.assertTrue(any(i["tipo"] == "sottodominio" and i["accesso"] in ("login", "login-amministratori")
                                for i in s.moduli[mid]["indirizzi"]), mid)
            self.assertTrue(motore.RE_NOME_ICONA.match(figura), figura)
            self.assertTrue(os.path.isfile(os.path.join(self.cartella, "icone", figura + ".svg")), figura)

    def test_ogni_pagina_dietro_al_login_ha_la_sua_figura(self):
        """Una pagina senza figura compare nel login con le iniziali di fabbrica, diversa da tutte le altre: e' successo
        alla Revisione degli interventi (11/12/2026). Chi aggiunge un modulo con una pagina dietro al login aggiunge
        anche la figura (marca/icone) e la riga in ICONE_DELLE_PAGINE."""
        s = controlla.carica(RADICE)
        senza = [mid for mid, m in s.moduli.items() if mid not in motore.ICONE_DELLE_PAGINE
                 and any(i["tipo"] == "sottodominio" and i.get("porta_locale")
                         and i["accesso"] in ("login", "login-amministratori") for i in m["indirizzi"])]
        self.assertEqual(senza, [])

    # Figure con un disegno loro dentro la cornice comune, invece del tratto delle altre. ICARO non e' dello stack: la
    # sua figura riprende il soggetto della sua icona (curve di livello, segnaposto pieno, due cerchi), con linee
    # disegnate apposta, perche' la si riconosca (13/12/2026, 2.5.3: "il piu' simile possibile" all'originale).
    FIGURE_CON_DISEGNO_PROPRIO = {"icaro.svg"}

    def test_le_figure_hanno_tutte_la_stessa_cornice(self):
        with open(os.path.join(self.cartella, "icone", "console.svg"), encoding="utf-8") as f:
            cornice = f.read().split("<path", 1)[0]
        riquadro = cornice.split("<g", 1)[0]          # il riquadro scuro con il bordo arancio
        for nome in sorted(os.listdir(os.path.join(self.cartella, "icone"))):
            with open(os.path.join(self.cartella, "icone", nome), encoding="utf-8") as f:
                testo = f.read()
            self.assertTrue(testo.startswith(riquadro), nome)
            if nome in self.FIGURE_CON_DISEGNO_PROPRIO:
                continue
            self.assertTrue(testo.startswith(cornice), nome)
            self.assertEqual(testo.count("<path"), 1, nome)

    def test_le_figure_con_un_disegno_proprio_ci_sono_e_restano_nei_colori_dello_stack(self):
        for nome in self.FIGURE_CON_DISEGNO_PROPRIO:
            with open(os.path.join(self.cartella, "icone", nome), encoding="utf-8") as f:
                testo = f.read()
            colori = set(re.findall(r"#[0-9A-Fa-f]{6}", testo))
            self.assertEqual({c.upper() for c in colori}, {"#14181D", "#FF7A1A"}, nome)

    def test_le_figure_sono_disegni_senza_programmi_ne_cose_prese_da_fuori(self):
        # l'ingresso le pubblica sotto l'indirizzo del login: dentro non ci deve essere niente che si esegue
        quante = 0
        for cartella, _, file in os.walk(self.cartella):
            for nome in file:
                if not nome.endswith(".svg"):
                    continue
                quante += 1
                with open(os.path.join(cartella, nome), encoding="utf-8") as f:
                    testo = f.read()
                self.assertTrue(testo.startswith("<svg "), nome)
                self.assertIsNone(re.search(r"<script|<foreignObject|\bon[a-z]+\s*=|href\s*=|url\(|<!ENTITY|<style", testo, re.I), nome)
        self.assertGreaterEqual(quante, 9)

    def test_i_colori_pubblicati_per_le_pagine_dei_moduli_sono_quelli_della_console(self):
        """marca/tema.json: l'aspetto dello stack come dati, per le pagine dei moduli che sanno prenderlo (la rete
        radio, da mesh2tak 1.32.0). Deve restare quello della console: qui si confronta voce per voce."""
        with open(os.path.join(self.cartella, "tema.json"), encoding="utf-8") as f:
            testo = f.read()
        self.assertLess(len(testo), 16384)
        tema = json.loads(testo)
        self.assertEqual(sorted(tema), ["carattere", "carattere_fisso", "caratteri", "chiaro", "dimensione", "formato", "icona",
                                        "predefinito", "raggio", "scuro"])
        self.assertEqual((tema["formato"], tema["predefinito"]), (1, "scuro"))
        with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
            pagina = f.read()
        della_console = {"scuro": re.search(r":root\{(.*?)\}", pagina, re.S).group(1),
                         "chiaro": re.search(r"html\[data-tema=chiaro\]\{(.*?)\}", pagina, re.S).group(1)}
        for serie, regola in della_console.items():
            variabili = dict(re.findall(r"--([a-z0-9-]+):(#[0-9a-fA-F]{3,6})\b", regola))
            attesi = {nome: variabili[nome] for nome in ("fondo", "carta", "bordo", "testo", "tenue", "accento", "bene",
                                                         "avviso", "male")}
            # (la console scrive il bianco in tre cifre; nel file i colori sono sempre di sei)
            attesi = {n: ("#" + "".join(c * 2 for c in v[1:]) if len(v) == 4 else v).lower() for n, v in attesi.items()}
            self.assertEqual(tema[serie], attesi, serie)
            for colore in tema[serie].values():
                self.assertRegex(colore, r"^#[0-9a-f]{6}$")
        # carattere, grandezza del testo e arrotondamento dei riquadri: quelli della console
        corpo = re.search(r"body\{[^}]*font:(\d+)px/[\d.]+ ([^;}]+)[;}]", pagina)
        self.assertEqual((tema["dimensione"], tema["carattere"]), (int(corpo.group(1)), corpo.group(2)))
        self.assertEqual(tema["raggio"], int(re.search(r"--raggio:(\d+)px", della_console["scuro"]).group(1)))
        self.assertRegex(tema["carattere"], r"^[A-Za-z0-9 ,\"'_-]{1,200}$")
        # (12/12/2026) i file del carattere: la pagina di un modulo non li ha, lo stack glieli da'. Sono quelli che la
        # console consegna, con la famiglia e i pesi scritti nel suo foglio di stile, e la licenza accanto
        self.assertEqual(tema["carattere_fisso"], re.search(r"--mono:([^;}]+)[;}]", pagina).group(1))
        self.assertRegex(tema["carattere_fisso"], r"^[A-Za-z0-9 ,\"'_-]{1,200}$")
        self.assertEqual([os.path.basename(x["file"]) for x in tema["caratteri"]], list(CARATTERI_DELLA_CONSOLE))
        for x in tema["caratteri"]:
            self.assertEqual(sorted(x), ["famiglia", "file", "peso"])
            self.assertRegex(x["famiglia"], r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,59}$")
            self.assertRegex(x["file"], r"^caratteri/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.woff2$")
            self.assertRegex(x["peso"], r"^[1-9]00( [1-9]00)?$")
            with open(os.path.join(self.cartella, x["file"]), "rb") as f:
                dati = f.read()
            self.assertEqual(dati[:4], b"wOF2")
            self.assertLess(len(dati), 200000)
            nome = os.path.basename(x["file"])
            self.assertIn(f'@font-face{{font-family:"{x["famiglia"]}";font-style:normal;font-weight:{x["peso"]};'
                          f'font-display:swap;src:url("/caratteri/{nome}") format("woff2")}}', pagina)
        self.assertIn(f'"{tema["caratteri"][0]["famiglia"]}"', tema["carattere"])
        self.assertIn(f'"{tema["caratteri"][1]["famiglia"]}"', tema["carattere_fisso"])
        for licenza in ("OFL-AtkinsonHyperlegibleNext.txt", "OFL-AtkinsonHyperlegibleMono.txt"):
            self.assertTrue(os.path.isfile(os.path.join(self.cartella, "caratteri", licenza)), licenza)
        # la figura della pagina della rete: la stessa che ha nel login
        self.assertEqual(tema["icona"], "icone/" + motore.ICONE_DELLE_PAGINE["rete-radio"] + ".svg")
        self.assertTrue(os.path.isfile(os.path.join(self.cartella, tema["icona"])))

    def test_i_colori_del_login_sono_solo_variabili(self):
        with open(os.path.join(self.cartella, "authentik-custom.css"), encoding="utf-8") as f:
            testo = f.read()
        self.assertLess(len(testo), motore.CSS_MARCA_MAX)
        senza_note = re.sub(r"/\*.*?\*/", "", testo, flags=re.S)
        # (12/12/2026) i caratteri dello stack: due @font-face che prendono i file dall'indirizzo del login, e nient'altro
        facce = re.findall(r"^@font-face\{[^}]*\}$", senza_note, re.M)
        self.assertEqual(len(facce), 2)
        for faccia, nome in zip(facce, CARATTERI_DELLA_CONSOLE):
            self.assertIn(f'src:url("{motore.PERCORSO_MARCA}/caratteri/{nome}") format("woff2")', faccia)
            self.assertTrue(os.path.isfile(os.path.join(self.cartella, "caratteri", nome)), nome)
            self.assertEqual(faccia.count("url("), 1)
        resto = re.sub(r"^@font-face\{[^}]*\}$", "", senza_note, flags=re.M)
        self.assertEqual(re.findall(r"^([^\s{}][^{]*)\{", resto, re.M), [":root ", ":root ", 'html[data-theme="dark"] '])
        for riga in re.findall(r"^[ \t]+(\S.*)$", resto, re.M):
            self.assertRegex(riga, r'^--[a-zA-Z0-9-]+: (#[0-9a-f]{6}|"Atkinson Hyperlegible (Next|Mono)", "RedHat[A-Za-z]+", (sans-serif|monospace));$')
        # niente che esca dalla pagina o che chiuda il foglio di stile in cui Authentik lo mette (Authentik cambia < > &)
        self.assertIsNone(re.search(r"@import|</|https?:|//", resto, re.I))
        self.assertNotIn("url(", resto)
        self.assertIsNone(re.search(r"[<>&]", senza_note))

    def test_il_servizio_dell_ingresso_vede_la_cartella_in_sola_lettura(self):
        with open(os.path.join(RADICE, "moduli", "ingresso", "servizi", "compose.yaml"), encoding="utf-8") as f:
            self.assertIn("      - ${TAKIT_RADICE:?}/marca:" + motore.MARCA_NELL_INGRESSO + ":ro\n", f.read())

    def test_il_file_per_authentik_con_i_file_veri(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copytree(self.cartella, os.path.join(d, "marca"))
        m = motore.marchio(mock.Mock(radice=d))
        self.assertEqual(sorted(m["icone"]), ["aprs", "backup", "console", "icaro", "node-red", "posta", "rete-meshtastic",
                                              "revisione", "tak-portal", "tak-server"])
        pagine = [{"sigla": "takit-console-admin", "nome": "Console takit", "modulo": "sistema"},
                  {"sigla": "takit-portale-takportal", "nome": "Portale", "modulo": "portale"},
                  {"sigla": "takit-rete-radio-meshtastic-casa", "nome": "Rete radio: casa", "modulo": "rete-radio", "elencata": True},
                  {"sigla": "takit-meteo-meteo", "nome": "Meteo", "modulo": "meteo"}]
        testo = motore.blueprint_del_marchio("https://authentik.esempio.org", pagine, m)
        self.assertEqual(re.findall(r'meta_icon: "https://authentik\.esempio\.org/takit-marca/icone/([a-z-]+)\.svg"', testo),
                         ["console", "tak-portal"])          # non le pagine dei gateway (nascoste) ne' i moduli senza figura
        self.assertNotIn("\t", testo)
        for riga in testo.splitlines():
            self.assertFalse(riga.rstrip() != riga, riga)


if __name__ == "__main__":
    unittest.main()
