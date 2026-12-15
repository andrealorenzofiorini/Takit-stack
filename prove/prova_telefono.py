"""Prove della console sul telefono, rifatta il 15/12/2026: la proposta "A, semplice da usare".

    python3 -m unittest discover -s prove -p "prova_*.py" -v

Il 14/12/2026 Andrea: "bisogna rivedere ampiamente la visualizzazione su dispositivi mobili, com'e' ora e' poco
fruibile"; dopo una prima correzione, "penso si possa fare meglio". Tra tre proposte ha scelto la prima ("mi piace come
grafica, ma vorrei che fosse semplice da usare"), poi la sua versione semplice ("Ok procedi"). Qui si controlla che la
pagina resti fatta cosi' e che sul computer non cambi niente; come si vede, lo si guarda con un browser vero
(docs/laboratorio.md). Le scorciatoie dei pulsanti (formato 19) si provano qui con il controllo delle schede.
"""
import json
import os
import re
import sys
import unittest

QUI = os.path.dirname(os.path.abspath(__file__))
RADICE = os.path.dirname(QUI)
sys.path.insert(0, QUI)
sys.path.insert(0, os.path.join(RADICE, "console"))
sys.path.insert(0, os.path.join(RADICE, "strumenti"))

import controlla  # noqa: E402
import finto  # noqa: E402
import prova_console as pc  # noqa: E402
import takit_console as c  # noqa: E402


def pagina():
    with open(os.path.join(RADICE, "console", "pagina.html"), encoding="utf-8") as f:
        return f.read()


def funzione(testo, nome):
    """Il corpo di una funzione della pagina, fino alla funzione dopo."""
    return testo.split(f"function {nome}(")[1].split("\nfunction ")[0]


def telefono(testo):
    return testo.split("@media (max-width:899px){")[1].split("\n}\n")[0]


class Scorciatoie(unittest.TestCase):
    """Formato 19: un pulsante puo' avere una scorciatoia, un nome corto e una riga sotto. Sul telefono la pagina del
    modulo mette in cima, in tessere, i pulsanti che ne hanno una."""

    def errori(self, azioni, formato=19):
        m = finto.modulo("uno", formato=formato, stato="pronto", servizi={"file": "servizi/compose.yaml"}, azioni=azioni)
        return controlla.controlla_modulo("uno", m, {}, cartella_sul_disco=None)

    @staticmethod
    def azione(aid="fa", **altro):
        return dict({"id": aid, "nome": "Fa", "descrizione": "", "file": "azioni/fa.sh", "argomenti": []}, **altro)

    def test_una_scorciatoia_e_un_nome_corto_e_una_riga_sotto(self):
        buona = {"nome": "Nuovo certificato", "sotto": "per un programma"}
        self.assertEqual(self.errori([self.azione(scorciatoia=buona)]), [])
        self.assertEqual(self.errori([self.azione(scorciatoia={"nome": "x" * 22, "sotto": "y" * 24})]), [])

    def test_le_forme_sbagliate_si_dicono(self):
        for cattiva in ("Nuovo certificato", {"nome": "Nuovo"}, {"nome": "Nuovo", "sotto": "x", "altro": "y"},
                        {"nome": "", "sotto": "x"}, {"nome": " Nuovo", "sotto": "x"}, {"nome": "x" * 23, "sotto": "y"},
                        {"nome": "x", "sotto": "y" * 25}, {"nome": 1, "sotto": "y"}):
            with self.subTest(cattiva=cattiva):
                errori = self.errori([self.azione(scorciatoia=cattiva)])
                self.assertEqual(len(errori), 1, errori)
                self.assertIn("'scorciatoia' e' un oggetto con 'nome'", errori[0])

    def test_al_massimo_quattro_per_modulo(self):
        s = {"nome": "Corto", "sotto": "sotto"}
        quattro = [self.azione(f"a{i}", scorciatoia=s) for i in range(4)]
        self.assertEqual(self.errori(quattro), [])
        errori = self.errori(quattro + [self.azione("a4", scorciatoia=s)])
        self.assertTrue(any("al massimo 4 azioni con 'scorciatoia'" in e for e in errori), errori)

    def test_c_e_dal_formato_19(self):
        errori = self.errori([self.azione(scorciatoia={"nome": "Corto", "sotto": "sotto"})], formato=18)
        self.assertTrue(any("voce 'scorciatoia' non prevista in un'azione (c'e' dal formato 19)" in e for e in errori), errori)
        self.assertEqual((controlla.FORMATO, controlla.FORMATI[-1]), (19, 19))

    def test_le_schede_vere(self):
        s = controlla.carica(RADICE, [])
        self.assertEqual(s.errori, [])
        con = {mid: [(a["id"], a["scorciatoia"]["nome"]) for a in m.get("azioni", []) if "scorciatoia" in a] for mid, m in s.moduli.items()}
        self.assertEqual(sorted(mid for mid, x in con.items() if x), ["copie", "nucleo-tak", "sistema", "sorveglianza"])
        for mid in ("copie", "nucleo-tak", "sistema", "sorveglianza"):
            self.assertEqual(s.moduli[mid]["formato"], 19, mid)
        self.assertEqual(con["nucleo-tak"], [("scadenze", "Scadenze"), ("prova-arruolamento", "Prova un utente"),
                                             ("certificato-amministratore", "Certificato"),
                                             ("certificato-programma", "Nuovo certificato")])
        # "Crea o modifica un utente" no: dove c'e' il login gli utenti li gestisce il portale
        self.assertNotIn("utente", dict(con["nucleo-tak"]))
        # "Riavvia il TAK Server" no: parte senza conferma, e in una tessera si preme troppo facilmente
        self.assertNotIn("riparti", dict(con["nucleo-tak"]))
        # della sorveglianza "Sospendi" e "Riattiva" si vedono una alla volta: le tessere restano tre
        self.assertEqual([x[0] for x in con["sorveglianza"]], ["giro", "pausa", "riprendi", "campanello"])

    def test_la_console_le_passa_alla_pagina(self):
        imp = pc.impianto(self, RADICE, dominio="lab.takit.org")
        dentro = json.loads(re.search(r"window\.STATO_FINTO=(.*?);</script>", c.anteprima(imp, utente="akadmin"), re.S).group(1))
        moduli = {m["id"]: m for m in dentro["stato"]["moduli"]}
        tak = {a["id"]: a["scorciatoia"] for a in moduli["nucleo-tak"]["azioni"]}
        self.assertEqual(tak["certificato-programma"], {"nome": "Nuovo certificato", "sotto": "per un programma"})
        self.assertIsNone(tak["utente"])
        self.assertTrue(all(a["scorciatoia"] is None for a in moduli["portale"]["azioni"]))


class Riepilogo(unittest.TestCase):
    """In cima un riquadro dice come va, con i servizi essenziali in fila; poi una cosa sola da fare adesso, le altre
    sotto "Poi". I moduli hanno la loro pagina."""

    def setUp(self):
        self.t = pagina()
        self.r = funzione(self.t, "pannelloRiepilogo")

    def test_la_frase_sta_in_un_riquadro_con_la_fila_dei_servizi(self):
        self.assertIn("const quadro=tel()?quadroTel(v):null;\n  p.append(quadro||v);", self.r)
        self.assertIn("if(daAvere.length&&!stato.errori.length&&quadro)quadro.append(cordataBreve(daAvere));", self.r)
        q = funzione(self.t, "cordataBreve")
        # la corda e' tratteggiata dal primo che non risponde in poi; in fondo i telefoni, come sul computer
        self.assertIn('f.append(el("i",i===0?"vuoto":prima?"rotta":""),el("span","nodo "+x.tipo),el("i",i===nodi.length-1?"vuoto":dopo?"rotta":""));', q)
        self.assertIn('nodi.push({tipo:come==="ok"?"fine":"vuoto",nome:"Telefoni e gateway",corto:"Telefoni",', q)
        # il nome corto si vede; chi usa il lettore di schermo sente il nome intero e come sta
        self.assertIn('b.append(el("span","solo-voce",x.nome+": "+x.come));', q)
        self.assertEqual([self.t.count(f"const {n}=") for n in ("nomeSenza", "nomeCorto")], [1, 1])

    def test_una_cosa_sola_da_fare_adesso(self):
        self.assertIn("if(cose.length&&!stato.errori.length&&quadro)adessoTel(p,cose);", self.r)
        a = funzione(self.t, "adessoTel")
        self.assertIn("let i=cose.findIndex(c=>c.titolo===adesso);if(i<0)i=0;", a)
        self.assertIn('"Da fare adesso · "+(i+1)+" di "+cose.length', a)
        # il pulsante grande e' arancione: vuol dire "premi qui"
        self.assertIn('const b=el("button","deciso",nomeDelVai(a));', a)
        self.assertIn('const b=pulsante(a.nome,"deciso",()=>{', a)
        # toccando una riga di "Poi", quella diventa la cosa da fare adesso
        self.assertIn('z.id="poi";z.append(el("h2",null,"Poi"));', a)
        self.assertIn("adesso=x.titolo;disegna(true);", a)

    def test_i_moduli_non_si_ripetono_nel_riepilogo(self):
        i = self.r.index("if(!quadro){\n  const inUso=x=>")
        self.assertLess(i, self.r.index('gruppo("Sistema",della("sistema"));'))
        self.assertLess(self.r.index('b.addEventListener("click",()=>vai("aggiuntivi",true));g.append(b);z.append(g);p.append(z);\n  }\n  }'),
                        self.r.index('if(!stati.length)p.append(el("p","tenue","Nessun modulo da mostrare."));'))

    def test_in_alto_il_nome_del_server(self):
        self.assertIn('if(tel()&&stato.dominio)document.getElementById("sotto").textContent=stato.dominio;', funzione(self.t, "disegna"))


class PaginaModuli(unittest.TestCase):
    def setUp(self):
        self.t = pagina()

    def test_moduli_e_una_pagina_della_barra(self):
        barra = self.t[self.t.index('<nav id="barra"'):self.t.index("</nav>", self.t.index('<nav id="barra"'))]
        self.assertEqual(re.findall(r'data-va="([a-z]+)"', barra), ["stato", "moduli", "sistema", "aiuto"])
        self.assertIn('const PAGINE_FISSE=["stato","aiuto","aggiuntivi","moduli"];', self.t)
        self.assertIn('else if(scheda==="moduli")pannelloModuli(p);', funzione(self.t, "disegna"))
        for vecchio in ("apriMenu", "menuAperto", "menu-aperto", 'id="apri-menu"'):
            self.assertNotIn(vecchio, self.t)

    def test_la_ricerca_trova_anche_le_azioni(self):
        m = funzione(self.t, "pannelloModuli")
        self.assertIn('i.placeholder="Cerca: certificato, utente, backup…";', m)
        # mentre si scrive la pagina non si ridisegna sotto le dita
        self.assertIn('i.addEventListener("focus",()=>{campiAperti=true;});i.addEventListener("blur",()=>{campiAperti=false;});', m)
        t = funzione(self.t, "trova")
        self.assertIn("for(const m of stato.moduli.filter(pronto))for(const a of azioniVisibili(m))", t)
        # prima chi ha la parola nel nome, poi nella scorciatoia, poi nella descrizione
        self.assertIn("const quanto=c(a.nome)?0:a.scorciatoia&&(c(a.scorciatoia.nome)||c(a.scorciatoia.sotto))?1:c(a.descrizione)?2:-1;", t)
        self.assertIn("azioni.sort((x,y)=>x[2]-y[2]);", t)
        self.assertIn('tessere("Moduli",moduli);', t)
        self.assertIn("()=>apriFoglio(m,a,classeAzione(m,a))", t)
        # "certificato" trova anche "Certificato" e "certificàto": niente maiuscole e niente accenti
        self.assertIn('const senzaAccenti=s=>(s||"").toLowerCase().normalize("NFD").replace(/[\\u0300-\\u036f]/g,"");', self.t)

    def test_in_fondo_chi_e_entrato_la_versione_e_il_tema(self):
        p = funzione(self.t, "piedeTel")
        self.assertIn('(FINTO?"Anteprima":"Collegato come "+stato.utente)+" · versione "+stato.console', p)
        self.assertIn('lic.append(a," · licenza AGPL-3.0");', p)
        self.assertIn('b.addEventListener("click",cambiaTema);', p)
        self.assertIn('for(const b of document.querySelectorAll("button[data-tema]"))b.addEventListener("click",cambiaTema);', self.t)
        self.assertIn("#lato{display:none}", telefono(self.t))


class PaginaDelModulo(unittest.TestCase):
    def setUp(self):
        self.t = pagina()
        self.m = funzione(self.t, "pannelloModulo")

    def test_in_cima_le_scorciatoie_sotto_le_altre_azioni(self):
        self.assertIn("const tutte=azioniVisibili(m), tessere=tel()?tutte.filter(a=>a.scorciatoia).slice(0,4):[], azioni=tutte.filter(a=>!tessere.includes(a));", self.m)
        self.assertIn('if(tessere.length)scorciatoie(k,m,tessere,a=>a.conferma&&!inCima(a)?"pericolo":"");', self.m)
        self.assertIn('if(tessere.length){const x=elencoChiuso("Altre azioni",altre.length,"altre");', self.m)

    def test_si_torna_ai_moduli_e_la_descrizione_si_accorcia(self):
        self.assertIn('if(tel()){const b=el("button","indietro","‹ Moduli");', self.m)
        self.assertIn('if(m.descrizione){d.append(el("p",tel()?"riassunto":null,m.descrizione));if(tel())d.append(bottoneAltro());}', self.m)
        self.assertIn("-webkit-line-clamp:3;line-clamp:3;", telefono(self.t))

    def test_un_indirizzo_lungo_va_a_capo_dopo_il_primo_punto(self):
        r = funzione(pagina(), "rigaIndirizzo")
        self.assertIn('if(punto>0&&punto<o.testo.length-1)n.append(o.testo.slice(0,punto+1),el("wbr"),o.testo.slice(punto+1));else n.append(o.testo);', r)
        self.assertNotIn("innerHTML", r)

    def test_la_scheda_e_l_ultima_operazione_non_prendono_lo_schermo(self):
        self.assertIn('const s=tel()?elencoChiuso("Scheda e dettagli tecnici",0,"scheda"):el("section","carta");', self.m)
        self.assertIn("if(m.ultimo)p.append(tel()?rigaUltima(m):postoRisultato(m.ultimo.id));", self.m)


class Foglio(unittest.TestCase):
    """Un'azione si apre in un foglio che sale dal basso: i dati uno alla volta, poi il lavoro, poi il risultato."""

    def setUp(self):
        self.t = pagina()

    def test_e_una_finestra_che_si_chiude(self):
        self.assertIn('<div id="foglio" role="dialog" aria-modal="true" aria-labelledby="foglio-titolo" hidden></div>', self.t)
        m = funzione(self.t, "mostraFoglio")
        # dietro il foglio la pagina non si raggiunge, nemmeno con la tastiera
        self.assertIn('for(const x of [document.querySelector(".app"),document.getElementById("barra")])x.inert=si;', m)
        self.assertIn('document.getElementById("velo").addEventListener("click",()=>chiudiFoglio());', self.t)
        self.assertIn('document.addEventListener("keydown",e=>{if(e.key==="Escape"&&foglio)chiudiFoglio();});', self.t)
        # mentre un file sale al server il foglio resta aperto: e' li' che si vede a che punto e'
        self.assertIn("if(!foglio||(carico&&carico.fatto>=0))return;", funzione(self.t, "chiudiFoglio"))
        # un pulsante con "hidden" si vedrebbe lo stesso, per la regola dei pulsanti: qui no
        self.assertIn("#pillola[hidden],#foglio [hidden]{display:none!important}", self.t)

    def test_sul_telefono_ogni_azione_passa_dal_foglio(self):
        self.assertIn("if(tel()){apriFoglio(m,a,classe);return;}", funzione(self.t, "filaAzione"))
        self.assertIn('const b=pulsante(a.nome,"primo",()=>{if(tel()){apriFoglio(m,a,"");return;}', self.t)
        a = funzione(self.t, "apriFoglio")
        # un'azione che non chiede niente parte subito: il foglio mostra il lavoro
        self.assertIn("if(!a.riceve&&!(a.chiede&&a.chiede.length)&&!a.conferma){lancia({modulo:m.id,azione:a.id},null,a.nome);return;}", a)

    def test_i_dati_uno_alla_volta(self):
        # ogni campo segna i suoi pezzi
        self.assertIn("for(const n of [...f.children].slice(giaQui))n.dataset.campo=c.id;", funzione(self.t, "apriCampi"))
        p = funzione(self.t, "aPassi")
        self.assertIn("const passi=gruppi.filter(g=>!g.gia).map(g=>[g]);if(!passi.length)passi.push([]);", p)
        self.assertIn('box=el("div","gia");box.append(el("p","occhiello","Già compilati"));', p)
        self.assertIn('if(passo)passo.textContent=passi.length>1?"Passo "+(i+1)+" di "+passi.length:"";', p)
        # Invio porta al passo dopo; solo dall'ultimo parte l'azione
        self.assertIn('f.addEventListener("submit",ev=>{if(qui<passi.length-1){ev.preventDefault();ev.stopImmediatePropagation();avanti.click();}},true);', p)
        # le password non sono mai "gia' scelte"
        self.assertIn('if(["password","password-nuova","certificato"].includes(g.c.tipo))return "";', p)

    def test_un_errore_riporta_al_passo_del_suo_campo(self):
        self.assertIn("const sbaglia=(testo,dove)=>{if(dove&&f.alCampo)f.alCampo(dove);sb.textContent=testo;sb.hidden=false;if(dove)dove.focus();};",
                      funzione(self.t, "apriCampi"))
        self.assertIn("f.alCampo=dove=>{", funzione(self.t, "aPassi"))

    def test_il_lavoro_e_il_risultato(self):
        self.assertIn("stato.in_coda=true;if(tel())apriLavoro(atteso,nome);disegna(true);if(!tel())window.scrollTo({top:0,behavior:\"smooth\"});",
                      funzione(self.t, "lancia"))
        self.assertIn("if(tel())apriLavoro(atteso,a.nome);disegna(true);if(!tel())window.scrollTo(", funzione(self.t, "apriCampi"))
        self.assertIn("if(tel()&&a)apriLavoro(atteso,a.nome);", funzione(self.t, "caricaFile"))
        # alla fine il risultato si apre nel foglio, sopra la pagina in cui si e'; sul computer come prima
        g = funzione(self.t, "aggiorna")
        self.assertIn("if(tel()){risultatoNelFoglio(id);disegna(true);}", g)
        self.assertIn("else{inEvidenza=id;const dove=schedaDi(e);", g)
        # un'operazione che non parte lo dice nel foglio
        self.assertIn("if(tel())nonPartito(nome,ultimoErrore);", funzione(self.t, "lancia"))

    def test_la_pillola_sopra_la_barra(self):
        self.assertIn('<button type="button" id="pillola" title="Mostra l\'operazione in corso" hidden></button>', self.t)
        p = funzione(self.t, "disegnaPillola")
        self.assertIn("vedi=!!(tel()&&!foglio&&stato&&!muto&&(corso||stato.in_coda||atteso));", p)
        l = funzione(self.t, "disegnaLavoro")
        self.assertIn("disegnaPillola();aggiornaFoglio();", l)
        # sul telefono il riquadro del lavoro resta solo per quello che non va
        self.assertLess(l.index('t.append(el("strong",null,"Non avviato"))'), l.index("if(tel()){c.replaceChildren();return;}"))


class Computer(unittest.TestCase):
    """Sul computer non cambia niente: tutto quello che e' nuovo passa da tel(), che guarda la larghezza dello schermo."""

    def test_tutto_dipende_dalla_larghezza(self):
        t = pagina()
        self.assertIn("const tel=()=>stretto.matches;", t)
        self.assertIn('const stretto=matchMedia("(max-width:899px)");', t)
        self.assertEqual(t.count("@media (max-width:899px){"), 1)
        # girando il telefono, o allargando la finestra, la pagina si ridisegna per lo schermo che c'e' adesso
        self.assertIn('stretto.addEventListener("change",()=>{chiudiFoglio();if(stato)disegna(true);});', t)
        self.assertIn("if(fermi())return;", funzione(t, "apriFoglio"))


if __name__ == "__main__":
    unittest.main()
