# Novità di ogni versione

Che cosa cambia, versione per versione, per chi amministra un server. Qui c'è solo quello che serve sapere prima di aggiornare.

Regole di questo file:

- una voce per versione, la più nuova in alto, con il titolo `## X.Y.Z (giorno/mese/anno)`;
- la voce si scrive **nello stesso commit che cambia il numero** (`VERSIONE` in `console/takit_console.py`): quando quel
  commit arriva in `main`, GitHub mette da solo l'etichetta `vX.Y.Z` e crea la release con questo testo
  (`.github/workflows/versioni.yml`);
- se la versione fa ripartire il TAK Server, la voce lo dice;
- niente nomi di persone e niente rimandi ad altri prodotti o ad altri server: è un testo per chiunque installi lo stack.

## 2.12.0 (2/1/2027)

- Riepilogo: ogni versione nuova di un modulo compare tra le cose da fare appena il controllo degli aggiornamenti la
  trova, anche mentre è "in verifica" (la prova su una copia, che il server fa da solo di notte) o "da controllare".
  Prima queste due si vedevano solo nella pagina del modulo: per l'Hub di ICARO, che passa sempre dalla prova su una
  copia, il Riepilogo non diceva nulla finché la prova non era passata. Sono righe normali, non avvisi; il pulsante
  "Aggiorna" compare solo per le versioni compatibili, come prima.
- Novità prima di aggiornare: accanto a ogni versione nuova di un modulo, nel Riepilogo e nella pagina del modulo, c'è la
  voce "Novità". Mostra in breve il testo che il progetto del programma pubblica a ogni rilascio su GitHub, nella lingua
  del progetto, per tutte le versioni tra quella installata e quella nuova, con il rimando alle note complete. Per lo
  stack c'era già ("Che cosa cambia").
- Hub di ICARO: le novità si leggono dalle immagini della versione nuova. Si vede la data di pubblicazione, se le
  immagini la riportano, e il testo dell'etichetta `org.icaro.novita`, se chi pubblica ICARO la scrive. Altrimenti la
  voce dice che le novità non sono disponibili.
- Per chi scrive un modulo: il controllo di una versione nuova può lasciare le novità in `$TAKIT_PROVA/novita.txt`.
- Assistente: le novità dei moduli non vengono passate al connettore, perché sono testo scritto da altri progetti.
- Le novità dei moduli compaiono dal primo controllo degli aggiornamenti dopo questo: ogni mattina, o subito con
  "Controlla gli aggiornamenti" nella pagina Sistema.
- Con l'aggiornamento riparte la console e viene ripetuta automaticamente l'installazione dell'Assistente, dove è
  installato: il connettore non risponde per qualche secondo. Il TAK Server non riparte.

## 2.11.1 (2/1/2027)

- Voce (Mumble): dopo un riavvio del server il server della voce restava spento, finché la sorveglianza non lo riaccendeva
  (circa venti minuti). Ora riparte insieme agli altri moduli.
- Dopo l'aggiornamento viene ripetuta automaticamente l'installazione del modulo Voce, dove è installato: chi è collegato
  alla voce si scollega per qualche secondo. Il TAK Server non riparte.

## 2.11.0 (29/12/2026)

- Nuovo modulo aggiuntivo **Video dei droni (MediaMTX)**: il video in diretta di un drone nel pannello DRONI di ICARO Web.
  - Richiede l'Hub di ICARO, dalla versione 0.3.6 (la prima con il pannello DRONI). Nel DNS non serve nulla di nuovo.
  - Vanno aperte nel firewall del fornitore del server le porte 1935 e 8554 (TCP) e 8189 (UDP e TCP).
  - "Crea l'indirizzo per un drone" prepara il foglio per il pilota. Ogni drone ha la sua password e trasmette solo nel
    suo flusso. Il video e la password viaggiano senza cifratura fino al server.
  - I video si guardano solo da ICARO: a ogni richiesta si chiede a ICARO se la persona può vedere proprio quel video. Se
    ICARO lasciasse aperto quel controllo il modulo non si installa, e la sorveglianza lo segnala.
  - Si apre solo un video che è nel pannello DRONI: un drone che non manda la posizione al TAK Server va aggiunto a mano,
    con il pulsante + e il nome del flusso.
  - Il flusso live/prova è un video di prova sempre disponibile, per verificare tutto senza un drone. Va aggiunto al
    pannello come gli altri.
  - Nessun video viene registrato sul server. Senza copertura dati dove si trova il pilota il video non parte.
- Schede dei moduli, formato 20: una pagina può far servire alcuni percorsi da un altro modulo, dopo il suo permesso.
- Hub di ICARO: il lavoratore può usare fino a 4 GB di memoria. Dalla 0.3.6 servono per preparare di notte le zone UAS,
  che con il limite di prima restano vuote. Non entrano nei backup.
- Con l'aggiornamento riparte la console e si reinstalla automaticamente l'Hub di ICARO, se installato: per qualche minuto
  ICARO Web può non rispondere. Il TAK Server non riparte.

## 2.10.0 (29/12/2026)

- Installazione guidata fino alla fine. Il comando nel terminale resta uno solo:
  - `installa.sh` controlla che i nomi del dominio portino al server e, se sono sbagliati, si ferma e indica i record da
    creare; poi elenca le porte da aprire nel firewall del fornitore;
  - se viene interrotto a metà, rilanciandolo riprende da dove era rimasto;
  - installati i moduli necessari, il Riepilogo mostra "Completare l'installazione": codice dal telefono, email, backup con
    chiave e archivio esterno, allarme esterno, moduli aggiuntivi, un telefono di prova, collaudo, accesso diretto. I passi
    facoltativi si possono saltare.
- Sui server già installati la guida non compare e non cambia nulla.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.9.1 (29/12/2026)

- Corretto il ripristino di un backup su un server appena installato: il login si installava automaticamente con segreti
  nuovi e "Ripristina un backup" veniva poi rifiutato. Ora `installa.sh` chiede se il server va rifatto da un backup: con
  la risposta "sì" nessun modulo si installa prima e il Riepilogo indica i passi del ripristino.
- Sui server già installati non cambia nulla.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.9.0 (28/12/2026)

- Nuovo modulo aggiuntivo **Voce (Mumble)**: un server per parlare a gruppi dal telefono, tenendo premuto un tasto.
  - Usa lo stesso nome e lo stesso certificato pubblico del TAK Server: nel DNS non serve nulla di nuovo.
  - Va aperta la porta 64738, in TCP e in UDP, nel firewall del fornitore del server.
  - Si entra solo con l'account del portale: con il certificato TAK personale (X Voice in OmniTAK e accanto ad ATAK, senza
    scrivere nulla) oppure con nome utente e password del login (le altre app Mumble).
  - I canali della voce sono i canali TAK assegnati alla persona nel portale. Chi ha un canale in sola lettura ascolta e
    non parla; chi non ne ha nessuno entra ma non sente nessuno. I nomi dei canali li vedono tutti.
  - Le modifiche fatte nel portale valgono in un paio di minuti, anche per chi è collegato: un canale tolto si lascia, un
    utente disattivato o un certificato revocato vengono scollegati.
  - Se il controllo degli accessi si ferma non entra nessuno; chi è già collegato continua a parlare.
  - La voce passa da internet e non viene registrata. Dove non c'è copertura dati non funziona: non sostituisce le radio.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.8.2 (24/12/2026)

- Assistente: un collegamento attivo non si perde più quando arrivano molte registrazioni di altri programmi,
  né quando il login smette di rispondere a metà di un rinnovo.
- Accesso diretto alla console: dopo cinque password sbagliate si ferma per cinque minuti solo l'indirizzo che ha
  sbagliato, non più tutti.
- "Mostra le modalità di accesso": gli ingressi con la chiave di un utente diverso dall'amministratore (per esempio un
  gateway radio) non risultano più fatti "con una chiave che non c'è più".
- Con l'aggiornamento riparte la console e si reinstalla automaticamente solo il modulo Assistente, se installato
  (pochi secondi, con le pagine ferme per qualche secondo). Il TAK Server non riparte.

## 2.8.1 (21/12/2026)

- Assistente: la pagina di conferma del collegamento respingeva "Consenti" con "Richiesta non valida" (il browser non
  indicava la provenienza della richiesta). Corretto.
- Con l'aggiornamento riparte la console e si reinstalla automaticamente solo il modulo Assistente, se installato
  (pochi secondi, con le pagine ferme per qualche secondo). Il TAK Server non riparte.

## 2.8.0 (21/12/2026)

- Nuovo modulo aggiuntivo **Assistente**: un connettore MCP con cui un assistente AI legge lo stato del server per
  conto di un amministratore (moduli, sorveglianza, risultati delle operazioni, memoria e disco) ed esegue solo
  pulsanti di sola lettura, come i controlli dei moduli e il rapporto per l'assistenza. Si collega dal login unico,
  solo per gli amministratori, e ogni richiesta resta nel registro. Richiede il nome `mcp.<dominio>` nel DNS. Guida:
  `docs/assistente.md`.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.7.1 (16/12/2026)

- "Prepara un rapporto per l'assistenza":
  - nuova sezione "Sorveglianza": l'ultimo giro, con quello che non è a posto e quanti controlli sono a posto;
  - nei registri del TAK Server si contano per indirizzo anche i collegamenti interrotti prima di presentare un
    certificato ("Connection reset by peer"), non solo quelli respinti;
  - sezione "Hub di ICARO": i lavori riusciti non risultano più tra gli errori, le barre di avanzamento dei download
    non sporcano l'elenco e le richieste di file che non ci sono si contano per file;
  - se il registro del database del TAK Server non ha righe, il rapporto lo dice invece di lasciare la sezione vuota.
- "Controlla l'Hub di ICARO": se mancano le carte Topo Alpi lo dice con il loro nome. Prima scriveva "la cartella delle
  carte è vuota", sotto una riga che dava alle carte più di un gigabyte (le pagine di ICARO Web e le altre carte).
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.7.0 (15/12/2026)

- La console sul telefono è stata rifatta. Sul computer non cambia nulla.
  - Riepilogo: in cima un riquadro dice come va, con i servizi essenziali in fila; sotto c'è una sola cosa da fare
    adesso, con il suo pulsante. Le altre sono sotto "Poi": toccandone una, diventa quella da fare adesso.
  - "Moduli", nella barra in basso, è una pagina: una ricerca, che trova anche le azioni (per esempio "certificato" o
    "backup"), e i moduli in tessere su due colonne. In fondo: utente, versione, sorgente e tema.
  - La pagina di un modulo: in cima, in tessere, le azioni che si usano di più; le altre sotto "Altre azioni", la
    scheda sotto "Scheda e dettagli tecnici". Una descrizione lunga si ferma alla terza riga ("Continua a leggere").
  - Un'azione si apre in un foglio che sale dal basso: i dati si chiedono uno alla volta, e quelli già compilati si
    possono cambiare. Poi il foglio mostra l'avanzamento e, alla fine, il risultato, con il file da scaricare se c'è.
    Il foglio si può chiudere: l'operazione continua e resta visibile sopra la barra in basso.
  - In alto, sotto "takit", c'è il nome del server.
- Schede dei moduli, formato 19: un pulsante può avere una scorciatoia (un nome corto e una riga sotto). Sul telefono
  i pulsanti con la scorciatoia sono le tessere in cima alla pagina del modulo. Le hanno TAK Server, Backup, Sistema e
  Sorveglianza.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.6.2 (14/12/2026)

- Il risultato di "Certificato TAK dell'Hub" cita il pulsante della pagina del TAK Server con il nome attuale,
  "Revoca l'accesso a un programma". Il controllo della sorveglianza sul codice dal telefono si chiama "Codice dal
  telefono per gli amministratori". Allineati altri testi: pagina del login, "Libera spazio sul disco", domanda sul
  ruolo nell'installazione dell'Hub di ICARO.
- "Prepara un rapporto per l'assistenza":
  - i collegamenti respinti sulla porta dei telefoni (programmi che esplorano internet, senza un certificato valido)
    non coprono più gli altri errori del TAK Server: vengono contati, per indirizzo, in una riga;
  - con l'Hub di ICARO installato c'è una sezione dedicata: il risultato di "Controlla l'Hub di ICARO" e gli errori
    recenti dei suoi contenitori;
  - un contenitore senza indirizzo proprio è indicato come "nessuno" invece di "invalid IP"; un conteggio a zero non
    è più segnalato come errore.
- Con l'aggiornamento riparte solo la console; nessun modulo si reinstalla. Il TAK Server non riparte.

## 2.6.1 (14/12/2026)

- "Hub di ICARO": le cartelle di carte e meteo diventano leggibili anche dal programma che serve le pagine di ICARO.
  Prima non riusciva a leggerle ("Permission denied"), e in ICARO Web dal computer mancavano i livelli meteo e le carte
  locali. "Controlla l'Hub di ICARO" ora verifica anche questo.
- "Diagnosi per il gestore di ICARO": dei registri dei lavori restano davvero le ultime 200 righe, e delle barre di
  avanzamento solo l'ultimo stato (prima diventavano migliaia di righe).
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo e sistema le cartelle: pochi secondi, le
  immagini restano. Per il resto riparte solo la console. Il TAK Server non riparte.

## 2.6.0 (14/12/2026)

- Nuovo modulo aggiuntivo "APRS (aprs2tak)": porta sulla mappa TAK le posizioni APRS delle stazioni di altre
  organizzazioni (sezioni di radioamatori, protezione civile), da un elenco di nominativi per organizzazione. Solo
  ricezione, da internet (APRS-IS): non trasmette nulla, né via radio né su internet.
- Ogni organizzazione ha un canale del TAK Server e un certificato che scrive solo in quel canale. Gli utenti che fanno
  parte del canale vedono le sue stazioni e le mostrano o nascondono come gli altri canali. Il certificato viene creato
  automaticamente quando si aggiunge l'organizzazione, dalla pagina APRS o dalla console.
- La pagina APRS (`aprs.<dominio>`, dietro il login, solo amministratori) gestisce organizzazioni, elenchi di
  nominativi anche lunghi, zona e aspetto sulla mappa, e mostra stazioni ricevute e collegamenti. Nella console:
  "Controlla APRS", "Aggiungi un'organizzazione", "Rimuovi un'organizzazione", "Aggiorna i certificati delle
  organizzazioni".
- Organizzazioni e certificati entrano nei backup. La sorveglianza invia un avviso se APRS-IS o il TAK Server restano
  scollegati per più di 15 minuti, o se il certificato di un'organizzazione manca o è scaduto.
- Il modulo si installa solo su richiesta, da "Moduli aggiuntivi". Con l'aggiornamento riparte solo la console. Il TAK
  Server non riparte.

## 2.5.9 (13/12/2026)

- "Hub di ICARO": il certificato TAK dell'Hub torna a leggere soltanto, come nella 2.5.6. ICARO Web dal computer
  continua a mostrare quello che arriva nei canali scelti; l'Hub non scrive più nel TAK Server. Le app di ICARO
  mandano già la loro posizione con il loro certificato: scrivendo, l'Hub le rimandava con un'unica identità, nel
  canale scelto e non in quelli della persona. Per mandare dati da ICARO Web c'è "EUD di emergenza", con il
  certificato personale.
- Se il pulsante "Certificato TAK dell'Hub" era già stato premuto con la 2.5.7 o la 2.5.8, l'Hub scrive ancora finché
  non lo si ripreme. "Controlla l'Hub di ICARO" lo segnala.
- "Diagnosi per il gestore di ICARO": nel file c'è di nuovo l'elenco delle immagini in uso (`immagini.txt`), con
  etichette, impronte e versione dichiarata. Nella 2.5.8 restava vuoto per un errore del pulsante.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.8 (13/12/2026)

- "Hub di ICARO": nuovo pulsante "Diagnosi per il gestore di ICARO". Crea il file che il gestore di ICARO chiede per
  capire un problema, lo stesso di `icaro-setup.sh diagnosi` del suo pacchetto, a partire dall'Hub installato dallo
  stack: stato, impostazioni e registri dei contenitori. Password, chiavi e codici vengono tolti; restano nomi degli
  utenti e indirizzi nei registri. Il file si scarica dalla pagina dell'Hub. Non cambia nulla.
- Lo script `icaro-setup.sh` del pacchetto di ICARO non va usato su un server con lo stack: non trova il suo `.env`, e
  l'installazione che propone metterebbe un secondo Hub accanto a quello dello stack.
- Pronto per la versione 0.3.2 di ICARO: il programma e il lavoratore vedono la cartella delle carte OpenFreeMap
  (`carte/maps`), e le pagine rispondono anche al nome `edge`, come nel pacchetto 0.3.2.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.7 (13/12/2026)

- "Hub di ICARO": il certificato TAK dell'Hub scrive e legge nei canali scelti (nella 2.5.6 leggeva soltanto), come il
  certificato per i gateway della rete radio. ICARO Web dal computer mostra quello che arriva in quei canali, e l'Hub
  vi invia i dati di ICARO: i disegni, appena si collega, e le posizioni recenti dei suoi utenti. L'Hub non indica più
  un gruppo di destinazione suo: quello che invia arriva nei canali scelti.
- Attenzione: le posizioni inviate sono quelle degli utenti di ICARO di qualunque agenzia, e le riceve chiunque sia nei
  canali scelti. Per tenerle separate conviene un canale apposito per ICARO, in cui entrano solo i dispositivi che
  devono scambiare dati con ICARO. La conferma del pulsante lo ricorda.
- Se il pulsante era già stato premuto con la 2.5.6, il programma dell'Hub resta in sola lettura finché non si
  ripreme "Certificato TAK dell'Hub" (stessi canali o altri). "Controlla l'Hub di ICARO" indica il verso del
  collegamento e lo ricorda.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.6 (13/12/2026)

- "Hub di ICARO": nuovo pulsante "Certificato TAK dell'Hub". Dalla versione 0.3.1 di ICARO, ICARO Web aperto dal
  computer non è un EUD: non invia la posizione e mostra i dati TAK ricevuti dall'Hub, che li ascolta con un suo
  certificato (oppure diventa EUD per la sessione con "EUD di emergenza"). Il pulsante crea per l'Hub un certificato
  che legge soltanto, nei canali scelti da un elenco, senza mai essere amministratore; lo consegna all'Hub, riavvia il
  programma dell'Hub (pochi secondi) e verifica il collegamento con il TAK Server. Ripremuto, cambia i canali.
- Attenzione: quello che arriva nei canali scelti è visibile a chiunque acceda a ICARO Web, di qualunque agenzia. La
  conferma del pulsante lo ricorda.
- "Controlla l'Hub di ICARO" indica anche se l'Hub ascolta il TAK Server e in quali canali. Disinstallando l'Hub,
  l'ascolto del TAK Server viene tolto e il certificato rimosso dalla sua cartella.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.5 (13/12/2026)

- "Hub di ICARO": le versioni nuove si verificano automaticamente, come quelle del login e degli altri moduli, senza
  attendere un aggiornamento dello stack. Dopo il controllo degli aggiornamenti un controllo leggero legge dal registro
  le tre immagini della versione, senza scaricarle: che esistano per il processore del server, che dichiarino quella
  versione e che non siano diverse da quelle già note con lo stesso numero.
- Poi la versione si prova su una copia dell'Hub: di notte, se il server è poco utilizzato, oppure subito con "Prova
  su una copia" nella pagina del modulo. La copia usa una copia del database (senza i dati delle carte OSM) e dei dati
  dell'Hub, su una rete chiusa: l'Hub in uso non si ferma. Si verifica che il programma si avvii con quei dati, che
  dichiari la versione giusta, che usi il login di questo server, che la pagina sulla privacy mostri l'email scelta
  all'installazione e nessun altro indirizzo, che pagine e collegamento continuo funzionino e che il lavoratore legga i
  suoi orari. Se la prova passa compare "Aggiorna alla …"; prima dell'aggiornamento il database viene salvato.
- Una versione che non passa la prova non si installa: la pagina del modulo indica il motivo e le sue immagini vengono
  rimosse. Se la prova non si può eseguire (database spento, spazio sul disco insufficiente, copia che non risponde),
  si ripete la notte successiva.
- "Versioni di ICARO pubblicate" indica per ogni versione se è in uso, provata dai manutentori dello stack o verificata
  su una copia su questo server. Testi dei pulsanti dell'Hub allineati al resto della console.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.4 (13/12/2026)

- Testi più chiari e uniformi in tutta la console: pagina, pulsanti, descrizioni, avvisi, email e risultati delle
  operazioni. Niente più seconda persona né frasi in prima persona; le istruzioni sono all'infinito ("premere",
  "verificare"). Le regole sono in `docs/testi.md`.
- Pulsanti rinominati, con le stesse funzioni: per esempio "Rimetti un backup" ora è "Ripristina un backup", "Fai un
  backup adesso" è "Esegui un backup ora", "Imposta l'allarme da fuori" è "Configura l'allarme esterno", "Spegni la
  federazione" è "Disattiva la federazione", "Togli una chiave" è "Rimuovi una chiave", "Fai il collaudo del server" è
  "Esegui il collaudo del server", "Server federati" è "Mostra i server federati". Per gli eventi della sorveglianza
  "Ho visto" è diventato "Segna come letto".
- Termini cambiati: l'accesso alla console con la sola password si chiama "accesso diretto"; i "rimedi automatici"
  della sorveglianza sono i "ripristini automatici"; nella pagina "Posta di servizio" i campi "Indirizzo che manda" e
  "Chi riceve gli avvisi" ora sono "Indirizzo mittente" e "Destinatari degli avvisi" (i valori salvati restano).
- Corretto: nel caricamento di un backup dalla console la data compariva come "del del …".
- Dopo l'aggiornamento riparte solo la console. Nessuna installazione viene ripetuta e il TAK Server non riparte.

## 2.5.3 (13/12/2026)

- "Hub di ICARO": nella pagina iniziale del login l'applicazione ICARO ha una figura nella cornice e nei colori delle
  altre applicazioni dello stack, con il soggetto dell'icona di ICARO (curve di livello e segnaposto), al posto
  dell'icona dell'Hub. Senza la cartella del marchio resta l'icona dell'Hub.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo per cambiare la figura: pochi secondi, le
  immagini restano. Per il resto riparte solo la console. Il TAK Server non riparte.

## 2.5.2 (13/12/2026)

- "Hub di ICARO": l'email di contatto per la privacy, chiesta all'installazione, ora viene accettata. Le schede dei
  moduli possono chiedere un indirizzo email tra i dati dell'installazione (formato 18).
- Sorveglianza: un evento già avvenuto, come un riavvio del server non richiesto, ha il pulsante "Ho visto" accanto ad
  "Apri". Una volta segnato esce dalle cose da fare per tutti gli amministratori e resta nella pagina "Sorveglianza"
  con l'indicazione di chi l'ha visto e quando. Un evento nuovo torna tra le cose da fare.
- Riepilogo: il riquadro dei servizi da cui dipendono gli altri si chiama "Servizi essenziali".
- La nota sopra i dati dell'installazione di un modulo ora indica che si possono modificare anche in seguito
  ("Cambia i dati scritti all'installazione").
- Dopo l'aggiornamento riparte solo la console. Nessuna installazione viene rifatta e il TAK Server non riparte.

## 2.5.1 (13/12/2026)

- Tolto il modulo "ICARO", che collegava al login un Hub di ICARO in funzione su un altro server. Nello stack l'Hub
  gira su questo server con il modulo "Hub di ICARO", che il collegamento al login lo fa da solo: i due moduli usavano
  lo stesso collegamento e non andavano usati insieme.
- "Hub di ICARO": quando lo si disinstalla, prima si scollega dal login (icona e accesso), poi si spegne. Se non
  riesce a scollegarsi, resta installato e si può riprovare.
- Se l'Hub di ICARO è installato, dopo l'aggiornamento si reinstalla da solo: pochi secondi, le immagini restano. Per
  il resto riparte solo la console. Non fa ripartire il TAK Server.

## 2.5.0 (12/12/2026)

- Nuovo modulo aggiuntivo del server centrale: **Hub di ICARO**, la parte server di ICARO (carte, meteo,
  pianificazione, ICARO Web) su questo server. Lo stack scarica le immagini di una versione rilasciata dal registro
  privato del gestore di ICARO, le controlla, le collega al login unico e mette database e dati nei backup. È in
  lavorazione: non è ancora stato acceso su un server.
- Per installarlo, nella pagina "Hub di ICARO": prima "Accesso alle immagini di ICARO" (nome utente GitHub di un
  account a cui il gestore di ICARO ha dato la lettura delle immagini, e un suo token classic con il solo permesso
  `read:packages`), poi "Installa", che chiede l'email di contatto per la pagina pubblica sulla privacy e il ruolo di
  chi non amministra. Si installa la versione che lo stack conosce (0.3.0).
- Le versioni nuove di ICARO le annuncia il controllo degli aggiornamenti, nella console e per email; si installano
  con "Aggiorna alla ..." nella pagina del modulo, quando lo stack le conosce.
- Schede dei moduli: formato 18 (altri pulsanti "Apri" per la pagina di un modulo; versioni prese da un registro
  privato di immagini).
- Dopo l'aggiornamento riparte solo la console. Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.7 (12/12/2026)

- Console, sul computer: il marchio in alto e il piede in basso della colonna di sinistra restano fermi. Quando
  l'elenco dei moduli non ci sta nello schermo scorre solo l'elenco, e la voce della pagina aperta si porta dove si
  vede.
- Il piede della colonna occupa meno spazio: tre righe corte con chi è entrato e la versione dello stack
  ("versione X.Y.Z"), sorgente e licenza, "Tema chiaro". Il profilo del server e il codice esatto della versione sono
  nella pagina Sistema, sotto la descrizione.
- Dopo l'aggiornamento riparte solo la console. Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.6 (12/12/2026)

- Revisione degli interventi: dopo un aggiornamento del modulo il contenitore continuava a usare il programma di prima,
  e la pagina rispondeva "errore non previsto" mentre l'aggiornamento diceva che era andato bene. Ora l'installazione
  aggiorna il programma dentro la sua cartella senza toglierla, Docker rifà il contenitore quando cambia la versione,
  e il controllo finale apre la pagina e guarda quale versione risponde: se serve, fa ripartire il contenitore una
  volta.
- Revisione: il controllo di ogni cinque minuti apre la pagina. Se la pagina non si apre il modulo risulta fermo, e la
  sorveglianza lo fa ripartire.
- Revisione: non si chiede più l'ora al TAK Server (gli orari del suo database sono già istanti). Con la Revisione
  1.1.1 la finestra delle posizioni è quella chiesta anche quando il database del TAK Server ha un altro fuso orario;
  con le versioni di prima, in quel caso, le posizioni cadevano ore dopo le chat. Dopo questo aggiornamento: Sistema,
  "Controlla gli aggiornamenti", poi "Aggiorna" sulla Revisione.
- Dopo l'aggiornamento la console rifà da sola l'installazione della Revisione, se è installata: per qualche secondo la
  sua pagina non risponde.
- Non fa ripartire il TAK Server.

## 2.4.5 (12/12/2026)

- Console: una veste nuova su tutte le pagine. Il carattere è Atkinson Hyperlegible, fatto per leggersi bene anche con
  poca luce; sta dentro lo stack, e la pagina non prende niente da internet. Lo stato di ogni modulo è un pallino
  (verde a posto, giallo da guardare, rosso fermo) con la parola accanto; l'arancio resta ai pulsanti che fanno
  partire qualcosa.
- Riepilogo: comincia con una frase in grande che dice come va, e con la cordata: i moduli necessari in fila, fino ai
  telefoni e ai gateway. Dal primo che non risponde in poi la corda è tratteggiata.
- Telefono: il menu è in basso (Riepilogo, Moduli, Sistema, Aiuto); "Moduli" apre l'elenco completo.
- "Aggiorna tutto": mentre lavora si vedono le tappe, nel Riepilogo e nella pagina Sistema; alla fine il riepilogo resta
  in cima al Riepilogo finché non lo si toglie.
- Prima di aggiornare, la riga della versione nuova nel Riepilogo dice che cosa cambia, con queste note. Vale dalla
  prossima versione: questo aggiornamento lo fa ancora la console di prima.
- Il login e la pagina del secondo accesso scrivono con lo stesso carattere. La pagina della rete radio lo prende da
  mesh2tak 1.33.0: dopo questo aggiornamento, sulla pagina della rete, "Aggiorna il server".
- Subito dopo l'aggiornamento l'ingresso riparte una volta, da solo, per pubblicare il carattere del login: per qualche
  secondo le pagine (console, login, portale) non rispondono. I telefoni già collegati al TAK Server non se ne
  accorgono. Succede di nuovo solo con una versione che cambi gli indirizzi delle pagine.
- Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.4 (11/12/2026)

- Rete radio: la pagina della rete prende l'aspetto dello stack, come la console e il login: colori (ardesia e
  arancio, con la serie chiara a scelta in fondo alla pagina), carattere e grandezza del testo, riquadri, pulsanti e
  la figura della pagina. Serve mesh2tak 1.32.0 o successiva: dopo questo aggiornamento, sulla pagina della rete,
  "Aggiorna il server". Con una versione di prima la pagina resta com'è.
- Lo stack pubblica il suo aspetto anche come dati (`marca/tema.json`), per le pagine dei moduli che lo sanno prendere.
- Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.3 (11/12/2026)

- Login: la pagina della Revisione degli interventi ha la sua figura, nello stile delle altre applicazioni. Prima
  compariva con le iniziali. Arriva da sola entro qualche minuto dall'aggiornamento.
- Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.2 (11/12/2026)

- Rete radio: il pulsante che prepara il certificato dei convertitori lancia mesh2tak con i permessi normali. Prima,
  alla prima installazione, le librerie del convertitore potevano nascere leggibili solo dall'amministratore del
  server, e il convertitore non partiva ("Permission denied").
- Non rifà nessuna installazione e non fa ripartire il TAK Server.

## 2.4.1 (11/12/2026)

- Schede dei moduli: tolta dai "Dettagli tecnici" la riga "Oggi".
- Rapporto per l'assistenza: avvisa se il server è acceso da meno di dieci minuti (i numeri sono quelli dell'avvio)
  e riporta che cosa dice lo schema del TAK Server di `updateinterval`.
- I risultati dei pulsanti dicono di mandare il rapporto "a chi cura lo stack".
- Installazioni nuove: la chiave segreta del login è più lunga. Su un server già installato non cambia.
- "Prova la versione nuova su una copia" del login aspetta il database definitivo della copia: prima poteva fallire
  a caso con "la copia del database non si carica".
- **Rifà l'installazione del TAK Server, che riparte**: per qualche minuto i telefoni possono restare scollegati,
  poi si ricollegano da soli.

## 2.4.0 (9/12/2026)

- I canali del TAK Server si scelgono da un elenco.
- La rete radio accetta più di un canale.
- "Riaccendi il codice per chi amministra" dice che il login può metterci fino a tre minuti.

## 2.3.1 (9/12/2026)

- Con Authentik 2026.11 l'elenco di utenti e gruppi risponde di nuovo dalla sua memoria: senza, ogni domanda del
  TAK Server diventava un accesso completo e il login restava sotto sforzo anche a server vuoto.
- "Controlla l'elenco" misura la risposta invece di guardare solo l'impostazione; la prova di una versione nuova
  del login su una copia fa lo stesso.
- Sorveglianza: avviso per chi amministra da più di un giorno senza il codice dal telefono.
- Il messaggio del blocco per troppe password sbagliate dice "al massimo 30 minuti".

## 2.3.0 (7/12/2026)

- Codice dal telefono (app di autenticazione) per chi amministra: si configura al primo accesso con un QR.
- Limite alle password sbagliate nel login: dopo cinque errori sullo stesso nome utente il login si ferma per quel
  nome, 30 minuti al massimo. Non vale per chi amministra, che è protetto dal codice.
- Pagina Login unico: "Togli il codice di un utente" e "Spegni/Riaccendi il codice per chi amministra".

## 2.2.0 (5/12/2026)

- La posta di servizio dello stack serve anche al login e al portale: nel login compare "Password dimenticata?",
  e c'è il pulsante "Manda un'email di prova dal login".
- Quando la posta cambia, la console rifà da sola l'installazione di login e portale.

## 2.1.3 (5/12/2026)

- Rete radio nei due sensi: il certificato dei convertitori legge e scrive.

## 2.1.2 (5/12/2026)

- Revisione degli interventi: il controllo finale dell'installazione non si ferma più su un apostrofo.

## 2.1.1 (4/12/2026)

- Prima installazione guidata, in cima al Riepilogo: i passi di chi amministra e quelli che fa la console.
- La password del primo amministratore del login la chiede il terminale durante l'installazione.

## 2.1.0 (4/12/2026)

- Su un server nuovo i moduli necessari si installano da soli; gli aggiuntivi restano una scelta di chi amministra.
- Il primo amministratore del login lo crea lo stack: il login non resta aperto al primo che ne apre l'indirizzo.
- Pagina Sistema riordinata: "Aggiorna tutto" è la prima riga.

## 2.0.1 (4/12/2026)

- Rifiniture senza funzioni nuove: l'aggiornamento dice i numeri di versione, il giro "Aggiorna tutto" lascia un
  riepilogo più pulito, i risultati non riportano più l'avanzamento di Docker.

## 2.0.0 (4/12/2026)

- Prima versione con la numerazione a tre numeri.
- "Aggiorna tutto": backup, stack, moduli con una versione nuova compatibile, collaudo e riepilogo con un pulsante.
- Un modulo installato per la prima volta parte dalla sua versione più recente che risulta compatibile.
- Moduli Collegamento e Revisione degli interventi.
