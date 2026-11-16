# Decisioni

Le decisioni prese, con la data e chi le ha prese. Le più recenti in alto. Una decisione superata non si
cancella: si aggiunge quella nuova e si segna la vecchia come superata.

## 16/11/2026

**Il sistema deve essere espandibile con altri moduli in futuro.** (Andrea)
Tradotto in regole: un modulo è una cartella con una scheda, scoperta da sola; può vivere in un'estensione fuori
da questo repository; un'estensione aggiunge e non ridefinisce; un profilo può estenderne un altro; a ogni tappa
il modulo di esempio deve entrare senza modificare lo stack. Vedi
[aggiungere-un-modulo.md](aggiungere-un-modulo.md).

**La licenza è GPL-3.0.** (Andrea, creando il repository)
Come `Takit-admin` e `mesh2tak`.

**Si parte con lo sviluppo di uno stack modulare, in un repository nuovo.** (Andrea)
Motivo: la console di infra-TAK è comoda ma non accetta moduli di terzi.

**Il repository si chiama `takit-stack` ed è privato.** (Andrea)

**`Takit-admin` e `mesh2tak` restano nei loro repository; qui sono richiamati come moduli.** (Andrea)
Motivo: il server takit e i gateway si aggiornano da lì. Si spostano solo quando lo stack nuovo prende il posto
di quello attuale.

**La prima prova si farà più avanti, su un server temporaneo Hetzner.** (Andrea)

**Il server takit in funzione non si tocca.** (Andrea)
Lo stack nuovo nasce e si prova altrove. Il passaggio del server centrale è una decisione separata (tappa 5).

**L'app client per i volontari sarà solo l'app ICARO.** (Andrea)
Condizioni consigliate da Claude, da confermare:
1. il server resta TAK standard, così enti esterni con ATAK o WinTAK possono collegarsi e ICARO resta sostituibile;
2. ATAK e TAK Aware restano la riserva finché ICARO non supera le prove di accettazione e un'esercitazione.

**`identita` e `portale` restano Authentik e TAK Portal.** (proposta di Claude, non contestata)
Motivo: ICARO dipende dal login unico e dagli attributi che TAK Portal scrive sugli utenti. Sono progetti
indipendenti da infra-TAK.

**CalTopo e AryaOS sono accantonati.** (Andrea)

**La console nuova si scrive qui, partendo da quella di `Takit-admin`.** (Claude, tappa 2)
Motivo: quella di `Takit-admin` è in servizio sul server di oggi e non si tocca. Questa legge le schede dei
moduli invece di un elenco fisso. Stesso autore e stessa licenza, quindi il codice si può riusare.

**Il formato 2 delle schede aggiunge i pulsanti (`azioni`) e la pagina propria (`pagina`).** (Claude)
Le schede di formato 1 restano valide e non vanno riscritte. I servizi (`servizi`) arriveranno con il formato 3.

**Un pulsante è solo un file `.sh` nella cartella del suo modulo, con argomenti fissi.** (Claude)
Motivo: gira come amministratore. Dalla pagina non arriva mai testo libero; con le schede sbagliate la console
si ferma del tutto invece di lanciare qualcosa su una mappa incoerente.

**Installare un'estensione vuol dire fidarsi di chi l'ha scritta.** (Claude, da tenere presente)
I suoi pulsanti girano come amministratore. I controlli proteggono dagli errori e dalla pagina, non da
un'estensione in malafede.

**Quali estensioni carica un server lo dice il file dell'impianto.** (Claude, provvisoria)
Insieme al profilo e al dominio. Da confermare quando arriva il motore (tappa 1), che dovrà leggere lo stesso file.

## Ancora da decidere

- Le domande aperte dei profili (vedi [quadro.md](quadro.md)).
- Se CloudTAK resta, ora che ICARO ha la versione Web.
