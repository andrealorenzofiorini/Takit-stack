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

**L'ingresso usa la rete del server e ogni modulo apre le sue pagine solo su 127.0.0.1.** (Claude, tappa 1)
Motivo: così l'ingresso, la sorveglianza e la console (che non sta in Docker) raggiungono tutti i moduli allo
stesso modo, e nessuna pagina è raggiungibile da fuori senza passare dall'ingresso.

**Un modulo è dato per caduto dopo due giri di sorveglianza falliti di fila.** (Claude)
Motivo: un singolo intoppo non deve mandare un'email. L'avviso parte quando cade e quando torna, non a ogni giro.

**Una copia a cui manca anche un solo dato dichiarato è "incompleta" e lo dice con un'email.** (Claude)
Viene tenuta lo stesso. Un dato che la scheda dichiara senza dire dove sta conta come mancante.

**I segreti stanno in un file a parte, mai nelle schede né nel file dell'impianto.** (Claude)
Quelli che si possono inventare li crea il motore, una volta sola; quelli che vengono da fuori (posta, archivio
delle copie) li scrive l'amministratore. La chiave che cifra le copie va conservata anche fuori dal server.

**I servizi di TAK Server e del portale non si scrivono alla cieca.** (Claude)
Motivo: dipendono dal pacchetto ufficiale e da collegamenti che vanno visti funzionare. Si scrivono in laboratorio.

**Ogni modulo si installa, si spegne e si riavvia da solo, dalla console.** (Andrea, 16/11/2026)
La console rispetta l'ordine delle dipendenze scritto nelle schede. Chieste anche, e ancora da fare: il
controllo automatico degli aggiornamenti di ogni modulo, il caricamento del pacchetto di tak.gov dalla console,
l'installazione di tutto a partire dalla console.

**Il primo giorno si entra nella console da un secondo accesso con password, che non si chiude da solo.** (Andrea)
Resta aperto finché l'amministratore non lo chiude dalla console. Aggiunta di Claude: si chiude solo entrando
dal login, così chi lo chiude non resta fuori; finché è aperto il Riepilogo lo ricorda.

**La password del secondo accesso la sceglie l'amministratore, al primo lancio del comando di installazione.** (Andrea)
Scritta due volte nel terminale, mai mostrata. Aggiunta di Claude: almeno 12 caratteri e niente di ovvio, perché
una password scelta è più debole di una casuale.

**Un solo comando nel terminale, `installa.sh`; tutto il resto dalla console.** (Andrea, con la precisazione di Claude)
La console non può installare se stessa: quel comando mette Docker e la console sul server e apre il secondo
accesso. Da lì in poi si lavora dal browser.

**Gli aggiornamenti non si installano da soli.** (Andrea)
La console controlla e avvisa; installa l'amministratore, con un pulsante. Motivo: un aggiornamento che parte
da solo durante un intervento può lasciare senza server.

## 17/11/2026

**I dati dell'autorità radice e dell'intermedia si chiedono durante l'installazione, e si segue la guida di TAK.** (Andrea)
"Installa TAK Server" chiede prima paese, regione, città, organizzazione, unità, nome della radice e nome
dell'intermedia. Autorità e certificati si creano con i comandi della guida ufficiale (TAK Server Configuration
Guide, Appendici B e C) e con gli script del pacchetto così come sono: `makeRootCa.sh`, `makeCert.sh ca <nome>`,
`makeCert.sh server takserver`, `makeCert.sh client admin`.

Dove la guida non è esplicita, le scelte fatte (Claude):
- alla domanda di `makeCert.sh ca` "le prossime firme le fa questa autorità?" si risponde sì: server,
  amministratore e dispositivi sono firmati dall'intermedia, come sul server takit di oggi;
- il server si fida del deposito dell'intermedia (`truststore-<nome>.jks`); la firma all'arruolamento usa
  `<nome>-signing.jks`, come dice l'Appendice C;
- i certificati chiesti dai dispositivi valgono 730 giorni, come quelli fatti da `makeCert.sh` (l'esempio della
  guida dice 30, che è un valore di esempio);
- non si crea il certificato di prova `user`: con l'arruolamento ogni dispositivo chiede il suo;
- la durata dell'intermedia resta quella dello script ufficiale, 2 anni (vedi sotto).

**L'autorità intermedia dura 2 anni, come da script ufficiale.** (Andrea, 17/11/2026)
Claude aveva proposto di allungarla, perché alla scadenza tutti i dispositivi rifanno l'arruolamento; farlo
voleva dire modificare lo script del pacchetto. Andrea ha scelto di restare sulla guida. Conseguenza da
gestire: la scadenza dell'intermedia va sorvegliata e il rinnovo preparato per tempo. La console non avvisa
ancora: è da fare.

**Le pagine protette dal login si dichiarano ad Authentik con un file scritto dal motore.** (Claude)
Niente passi a mano nella pagina di amministrazione di Authentik: il motore scrive un "blueprint" dalle stesse
schede da cui scrive il file dell'ingresso, e Authentik lo applica da solo. Le pagine `login-amministratori`
sono legate al gruppo `authentik Admins`. Nomi dei modelli e dei campi controllati sul sorgente e sullo schema
ufficiale di Authentik 2026.8.3; Authentik in questa sessione non si può accendere, quindi la prima prova vera
è in laboratorio.

**Il certificato dell'amministratore del TAK Server si consegna dalla console, con una password scelta lì.** (Claude, proposta ad Andrea senza obiezioni)
Il certificato vero resta sul server, protetto da un segreto che non esce. Il pulsante ne prepara una copia
protetta dalla password che l'amministratore sceglie in quel momento, scaricabile una volta sola entro 15
minuti. L'alternativa scartata era una password creata dalla console e mostrata una volta: meno da scrivere, ma
da copiare dallo schermo. La scelta è coerente con quella fatta per il secondo accesso.

**La copia consegnata usa la cifratura 3DES, non quella più recente di openssl.** (Claude)
È quella che importano tutti i sistemi e tutti i browser. Quella più recente viene rifiutata da alcuni con
"password sbagliata" anche quando è giusta, e un amministratore non ha modo di capire perché.

**Il controllo di salute del database del TAK Server è ridotto alla sola risposta del database.** (Claude)
Quello ufficiale verifica anche una lista di file, e nell'immagine costruita dal pacchetto 5.8-RELEASE-103 uno
di quei file non esiste: il contenitore risultava "non sano" anche se lavorava. Il controllo del server resta
quello ufficiale, e passa. Da rivedere a ogni pacchetto nuovo.

**Le immagini del TAK Server si costruiscono solo con BuildKit.** (Claude)
I file di costruzione del pacchetto sono scritti per quello. Con il costruttore vecchio di Docker il database
non nasce. `installa.sh` mette `docker-buildx`.

## Ancora da decidere

- Le domande aperte dei profili (vedi [quadro.md](quadro.md)).
- Se CloudTAK resta, ora che ICARO ha la versione Web.
