# La console

La console è la pagina unica da cui si gestisce lo stack. Non ha un elenco proprio di contenuti da mostrare: legge
le schede dei moduli e costruisce la pagina a partire da quelle. Un nuovo modulo, anche aggiunto con un'estensione,
compare automaticamente con la sua voce e i suoi pulsanti.

Deriva dalla console di `Takit-admin` (stesso autore, stessa licenza), che resta in servizio sul server takit attuale
e non viene modificata. Questa versione costruisce la pagina dalle schede ed è in uso sul server di prova.

I testi della console e dei moduli seguono le regole di [testi.md](testi.md) (dal 13/12/2026). Nelle note storiche
qui sotto alcuni nomi di pulsanti e di voci sono quelli dell'epoca.

## Che cosa si vede

- **A sinistra, l'elenco di quello che c'è su quel server, per famiglia** (dal 19/11, console
  `2.0.0-alfa.10`), ognuno con la sua spia:
  - **Sistema**: quello che fa parte dello stack e c'è sempre. La pagina "Sistema" (fino al 19/11 si chiamava
    "Console takit": tutto l'insieme è la console, una sua sezione non può chiamarsi così) riguarda il server
    e lo stack interi: aggiornare lo stack, riavviare il server, il rapporto per l'assistenza. La
    sorveglianza ha la sua pagina.
  - **Moduli**: quelli necessari perché il sistema funzioni (ingresso, login, TAK Server, portale). Si
    installano con la prima installazione; si possono spegnere, non togliere.
  - **Moduli aggiuntivi**: funzioni in più, di cui il sistema può fare a meno. Dal `2.0.0-alfa.11` ci sono
    anche **Backup** (fino al 19/11 "Copie di sicurezza") e **Posta di servizio**. Nell'elenco ci sono quelli
    in uso e la voce "Catalogo dei moduli" (fino alla `alfa.27` "Aggiungi o togli"), che apre la pagina con
    tutti: in uso, da aggiungere, non ancora disponibili.

  Sul computer la colonna resta ferma mentre scorre la pagina; marchio in alto e piede in basso restano fermi
  anche quando l'elenco non ci sta: scorre solo l'elenco in mezzo, e la voce della pagina aperta si porta dove si
  vede (12/12/2026; prima, su un portatile, scorreva tutta la colonna e il marchio spariva). Il piede sono tre
  righe corte: chi è entrato e la versione ("versione X.Y.Z"); sorgente e licenza; "Tema chiaro". Il profilo del
  server ("Server centrale") e il codice esatto della versione sono nella pagina Sistema, sotto la descrizione.
  Sul telefono (schermi sotto i 900 punti di larghezza) l'elenco è lo stesso, e si apre da "Moduli" nella barra
  in basso: vedi "Sul telefono", più sotto.
- **Riepilogo** (rifatto il 19/11, console `2.0.0-alfa.13`, perché gli avvisi erano riquadri alti e per agire
  bisognava cambiare pagina):
  - **una frase** che dice come va, in grande, al posto del titolo ("Tutti i servizi funzionano", "TAK Server non risponde",
    "2 moduli da verificare", "Mancano 2 moduli necessari"), con sotto il perché o quanti moduli rispondono; i conti
    compaiono solo se c'è qualcosa da distinguere (11/12/2026: prima era una riga in un riquadro);
  - **"Servizi essenziali"** (11/12/2026 come "La cordata", nome cambiato il 13/12 su richiesta): i moduli
    necessari in fila, nell'ordine in cui uno si regge sull'altro, fino a
    "Telefoni e gateway". Ogni anello dice lo stato a parole e porta alla pagina del modulo; dal primo che non
    risponde in poi la corda è tratteggiata. Sul telefono la fila è in piedi. Prende il posto delle tessere
    "Moduli". I segni di stato sono pallini (verde: funziona; giallo: da verificare; rosso: fermo); fino all'11/12 avevano una forma, come nella
    pagina della rete radio;
  - **"Da fare"**: un elenco, una riga per ogni cosa che aspetta chi amministra, dalla più urgente, ognuna con
    il pulsante che la risolve lì dove si legge. Dalla `alfa.39` (24/11/2026: "mostrare un avviso solo se
    c'è un problema") il segno "!" vuol dire che qualcosa non va; una cosa da fare quando si vuole ha il punto.
    Un modulo che non risponde ("Apri"); una versione nuova dello stack ("Aggiorna": se dopo
    si rifà l'installazione del TAK Server, la prima volta il pulsante si ferma a dirlo, vedi "Aggiornare lo stack"); una versione nuova di un modulo compatibile con lo stack ("Aggiorna",
    chiede conferma sotto la riga); l'avviso "nuova versione X disponibile, ma non compatibile" o "da verificare",
    con il motivo ("Apri"); il controllo di compatibilità che non riesce due volte di fila ("Controlla adesso"); la
    prova su una copia rimandata da tre notti ("Apri"); il server da riavviare ("Riavvia", con la conferma scritta
    nella scheda); backup spenti ("Attiva i backup"); posta non in uso ("Apri Posta di servizio": chiede sei dati,
    quindi porta alla sua pagina); l'accesso diretto ancora attivo ("Disattiva"); le installazioni che si stanno
    rifacendo da sole dopo un aggiornamento dello stack (una riga, senza pulsanti); un modulo la cui installazione
    va rifatta e non si sta rifacendo da sola, perché non è riuscita ("Aggiorna l'installazione", vedi "Aggiornare
    lo stack su un server"). Se non c'è niente da fare l'elenco non c'è;
  - **il server** in una striscia: processori, memoria, disco, da quanto è acceso; sotto, chiuso, chi lo sta
    usando;
  - una tessera per modulo, nelle tre famiglie; tra gli aggiuntivi l'ultima tessera è "Catalogo dei moduli". Un
    modulo aggiuntivo non in uso non compare e non pesa sul verdetto;
  - le ultime operazioni.

  Dopo aver premuto un pulsante dell'elenco si vede l'avanzamento in cima; alla fine la pagina passa a quella
  del modulo, dove c'è il risultato.
- **Prima installazione**: finché manca un modulo necessario, il Riepilogo mostra l'elenco dei moduli
  necessari nell'ordine in cui vanno installati, con quello da fare adesso. Dalla `2.1.0`, su un server nuovo, i
  necessari **si installano da soli** (4/12/2026: "l'installazione va in automatico sui moduli necessari e
  rimane a decisione dell'utente sui moduli aggiuntivi"). `installa.sh` lascia il file `prima-installazione.json`
  nella cartella di lavoro della console (comando `prima-installazione`, solo se il file dell'impianto l'ha scritto
  lui e niente è installato); finché c'è, chi lavora per la console, ogni volta che la coda è vuota, mette in coda
  "Installa" del prossimo modulo necessario, a nome di `takit-prima-installazione` ("la prima installazione" tra le
  ultime operazioni). Tre regole:
  - **aspetta** dove serve chi amministra: dati non scritti, pacchetto non caricato (il TAK Server). Appena c'è tutto
    lo installa da sola, senza che nessuno prema "Installa", e va avanti con il modulo dopo;
  - **si ferma** dove un'installazione non riesce (la sua, o una premuta a mano): non riprova da sola. Riparte
    quando quel modulo risulta installato;
  - **finisce** quando i necessari ci sono tutti e `akadmin` ha la password scelta: il file si toglie. I moduli
    aggiuntivi non li tocca mai.

  **La guida** (`2.1.1`; 4/12/2026: "l'installazione deve essere automatica ma guidata passo passo sulle parti
  che richiedono l'intervento del futuro amministratore, la prima password per akadmin deve essere scelta durante il
  processo di installazione"; "il terminale deve chiedere la password da dare ad akadmin"). Finché la prima
  installazione è in corso, in cima al Riepilogo c'è la carta "Prima installazione":
  - i passi di chi amministra, numerati: la password di `akadmin` (scelta nel terminale: qui si dice solo se c'è, e
    se manca si dà il comando `scegli-password`), il pacchetto e i dati che i moduli necessari chiedono. Si fanno
    sul posto. Si possono mandare **anche mentre un modulo si installa**: il caricamento va comunque in coda, e
    "Inserisci i dati" (`sistema-risposte`) in questo periodo non aspetta che la console sia libera. La carta indica
    "Richiesta registrata" finché chi lavora non la applica;
  - "Quello che fa la console": i moduli necessari e a che punto sono;
  - lo stato della carta è letto dal vivo dal servizio web (`guida` nello stato): quello scritto da chi lavora
    resta fermo per tutta la durata di un'installazione.

  **La password di `akadmin`**: `installa.sh` lancia `takit_console.py scegli-password` prima di far partire
  l'installazione. La password si scrive due volte, non si vede e non viene scritta: sul server va la sua impronta
  (PBKDF2 di Django, il formato di Authentik) in `/etc/takit-stack/primo-amministratore.impronta`, che legge solo
  l'amministratore. L'installazione del login la mette ad `akadmin` (solo se ha ancora la password provvisoria, o
  nessuna) e toglie il file. Se `akadmin` non c'era ancora, chi lavora riprova da solo, fino a tre volte.

  Su un server installato prima della 2.1.0 il file non c'è: non cambia niente.

  **La guida finale** (`2.10.0`; 29/12/2026: "deve essere tutto guidato [...] per arrivare ad un'installazione completa e
  funzionante"). Finita la prima installazione, `completamento.json` accende la carta "Completare l'installazione"
  (`guida_finale`). Un passo è fatto quando lo dice lo stato del server; il servizio web lo annota in
  `servizio/passi-finali.json`, così resta fatto. "Moduli aggiuntivi" e "Collegare un telefono" li segna chi amministra,
  perché da qui non si possono verificare. Finché un passo è aperto nella carta, non si ripete in "Da fare".

  **Un server da rifare con un backup** (`2.9.1`): `installa.sh` lo chiede prima di installare qualunque modulo
  (`TAKIT_RIPRISTINO=1` senza domande). Con la risposta "sì" il file `prima-installazione.json` ha la voce `ripristino`:
  niente si installa da solo, "Installa" viene rifiutato e il Riepilogo mostra la carta "Ripristino di un backup" al posto
  della guida. Il segno lo toglie il ripristino. Prima della 2.9.1 il login si installava da solo con segreti nuovi e
  "Ripristina un backup" lo rifiutava sempre.
- **Aiuto**: che cosa fare se qualcosa non funziona, come entrare se il login è fermo, come si aggiorna, che
  cosa fa lo stack da solo, i comandi di emergenza da copiare.
- **Pagina di un modulo**: nome, stato e descrizione in cima; a sinistra che cosa si può fare (in cima, se c'è,
  la versione nuova con il suo pulsante), a destra la scheda con quello che serve a chi amministra (indirizzo,
  versione, famiglia) e il resto sotto "Dettagli tecnici", chiuso (dal `2.0.0-alfa.14` anche i dati scritti
  all'installazione: si danno una volta); sotto, il risultato dell'ultima operazione. In vista ci sono i
  pulsanti che sono di quel modulo. Quello che vale per ogni modulo (riavviare, leggere il registro, rifare
  l'installazione, cambiare i dati scritti all'installazione) sta sotto la voce **"Manutenzione"**, chiusa: si
  apre da sola quando il modulo non risponde. Un modulo spento ha "Riaccendi" in vista.
- Il tema è scuro; il pulsante "Tema chiaro" lo cambia, e la scelta resta su quel dispositivo.

### Sul telefono

Dal `2.0.0-alfa.14` (richiesta del 19/11: "una visualizzazione ottimizzata per lo smartphone"). Una
versione per il telefono c'era già, ma era la pagina del computer rimpicciolita: in alto una fila di linguette
da far scorrere di lato, dove con otto sezioni non si capiva dove si era, e pulsanti alti 34 punti. Ora, sotto
i 900 punti di larghezza:

- **in alto resta ferma una barra** con il nome del server e una spia che dice come va tutto (verde, rossa se un
  modulo non risponde o la console è ferma), anche mentre si guarda un'altra pagina;
- **in basso c'è il menu** (dalla 2.4.5, 12/12/2026; prima era un cassetto che usciva da sinistra, aperto da un
  pulsante in alto): quattro voci dove arriva il pollice, Riepilogo, Moduli, Sistema, Aiuto.

Dalla 2.7.0 (15/12/2026) il telefono ha pagine fatte per lui; sul computer non cambia niente:

- **Riepilogo**: in cima un riquadro con la frase che dice come va e i servizi essenziali in fila; sotto, **una sola
  cosa da fare adesso**, con il suo pulsante grande. Le altre stanno sotto "Poi": toccandone una, diventa quella da
  fare adesso. Seguono il server in quattro numeri e le ultime operazioni. I moduli non si ripetono qui;
- **Moduli** (nella barra in basso; fino alla 2.6.2 apriva il menu intero): una ricerca che trova moduli e azioni
  ("certificato", "backup"; senza maiuscole e senza accenti), poi i moduli in tessere su due colonne. In fondo chi è
  entrato, la versione, il sorgente e il tema chiaro o scuro;
- **la pagina di un modulo**: "‹ Moduli" in alto; la descrizione si ferma alla terza riga ("Continua a leggere"); in
  cima alle azioni fino a quattro tessere, i pulsanti che la scheda indica come scorciatoie (`scorciatoia`, formato
  19, in `contratto-moduli.md`); le altre righe sotto "Altre azioni", la scheda sotto "Scheda e dettagli tecnici";
- **ogni azione si apre in un foglio che sale dal basso**: i dati uno alla volta ("Passo 1 di 4", "Avanti",
  "Indietro"; Invio porta al passo dopo), quelli già compilati in un riquadro con "Cambia"; un'azione con conferma
  chiede lì la conferma; un'azione che non chiede niente parte al tocco. Poi il foglio mostra il lavoro e alla fine
  il risultato, con il file da scaricare. Si chiude con la ✕, toccando fuori o con Esc: il lavoro continua e si vede
  in una pillola sopra la barra in basso; toccandola il foglio si riapre, e il risultato si apre da solo alla fine.
  Mentre il foglio è aperto la pagina dietro non si raggiunge, nemmeno con la tastiera;
- **tutto quello che si tocca è alto almeno 44 punti**; mentre si scrive la barra in basso si toglie;
- nella scheda di un modulo il nome di ogni voce sta sopra il suo valore; un indirizzo lungo va a capo dopo il primo
  punto;
- la pagina tiene conto della tacca e dei bordi arrotondati dello schermo; con il telefono girato la barra in basso
  si abbassa.

Il confine a 900 punti vuol dire che anche una tavoletta tenuta in piedi ha il menu in basso. Non c'è un'app da
installare: è la stessa pagina, allo stesso indirizzo, e si può aggiungere alla schermata iniziale dal menu
del browser del telefono.

L'impostazione (elenco a sinistra, tessere dei moduli, tema scuro) segue l'esempio delle console di gestione
più curate, quella di infra-TAK compresa. Il codice e lo stile sono scritti da capo: da infra-TAK non è stato
copiato nulla.

### La veste della pagina

Dal `2.0.0-alfa.17` (19/11: "l'impaginazione è troppo semplicistica e poco professionale").
I riquadri hanno una testata; i titoli di sezione hanno la loro riga; le voci che si aprono hanno una freccia
disegnata al posto del triangolo del browser; nella scheda di un modulo il nome di ogni voce sta sopra il suo
valore. Dietro la testata della pagina ci sono, appena visibili, le curve di livello di una carta. Tutto questo è
nel foglio di stile, in un blocco solo ("Veste").

Dalla `alfa.28` il Riepilogo è di nuovo **una colonna sola** (20/11: "non mi piace la visualizzazione del
riepilogo a 2 colonne"): sotto il verdetto la striscia del server, poi "Da fare", i moduli, le ultime operazioni. Sul
telefono l'ordine è lo stesso.

**"Azioni"** (dalla `alfa.28` come "Cosa puoi fare"; richiesta: "bisogna migliorare l'infografica"): ogni pulsante ha a sinistra un
segno che dice che genere di cosa fa (prova, crea, scarica, carica, togli, riavvia, aggiorna, torna indietro,
elenco, imposta, certificato, utente, spegni), scelto dal nome del pulsante e da quello che chiede o dà; sotto il nome
le etichette di quello che comporta: "chiede un dato" o "chiede N dati", "produce un file", "riceve un file dal
computer", "anche automaticamente ogni notte", "anche automaticamente, se necessario" e, in giallo, "fino a N minuti"
per i pulsanti che possono durare 20 minuti o più. Le tre voci chiuse hanno il loro segno: la luna per le operazioni automatiche,
la chiave inglese per la Manutenzione, il triangolo giallo per le Azioni delicate. La spiegazione resta sotto "info".

**La veste dell'11/12/2026** (dalla 2.4.5). Tre regole, in un
blocco solo del foglio di stile:

- **l'arancio indica ciò che si preme**: lo hanno il marchio e i pulsanti che fanno partire qualcosa. Le icone, i
  segni delle righe e la voce attiva del menu sono del colore del testo;
- **lo stato è un pallino più una parola** (12/12: "Lascia solo pallini, niente rombi o triangoli"): verde
  funziona, giallo da verificare, rosso fermo. Nel menu, dove la parola non c'è, chi sta bene ha un punto piccolo e
  gli altri un pallino più grande: si distingue anche senza vedere i colori;
- **il riquadro è per quello che chiede attenzione**: cose da fare, avvisi, lavoro in corso, risultato dell'ultima
  operazione, moduli da compilare. Il resto è un titolo con le sue righe. Sotto il nome di un pulsante quello che
  comporta ("chiede 2 dati", "produce un file") è una scritta, non una pillola.

**Il carattere** è Atkinson Hyperlegible Next (Mono per indirizzi e comandi), fatto per leggersi bene anche con poca
luce o con la vista stanca. I file stanno in `marca/caratteri/` con la loro licenza (SIL OFL 1.1: le due licenze
restano accanto ai file) e la console li consegna da sé a `/caratteri/<file>`: la pagina non prende niente da
internet. Se un file manca si vede il carattere del telefono o del computer.

### Quello che non serve a prima vista

Dal `2.0.0-alfa.15` (richiesta del 19/11: "mettiamo il non necessario a prima vista in un elenco come
quello di Note sulle schede"). Un elenco chiuso è una riga con il nome e, tra parentesi, quante cose ci sono
dentro; si apre toccandola e resta aperto finché si sta sulla pagina. Ci stanno:

- nel Riepilogo, **"Ultime operazioni (N)"**;
- nella pagina di un modulo, **"Operazioni automatiche (N)"** (fino al 13/12/2026 "Lo stack lo fa anche da solo"): i
  pulsanti che lo stack preme già da solo,
  ogni notte o quando la guardia lo decide (per il TAK Server: certificato pubblico, scadenze, database,
  ripartenza). Si possono premere lo stesso. Un pulsante che chiede conferma non finisce mai lì: resta tra le
  azioni delicate;
- il riquadro del **pacchetto di TAK Server**, quando il file è già caricato;
- nella pagina Sorveglianza, i controlli del server che vanno bene (**"Che cosa viene controllato (N)"**).

C'erano già: "Consumo per contenitore", "Manutenzione", "Azioni delicate", "Dettagli tecnici", "Note sulle
schede". Regola: resta in vista quello che chiede di fare qualcosa o che si usa spesso.

**La tendina "info"** (dal `2.0.0-alfa.16`, richiesta del 19/11 alle 16:52). Di ogni pulsante si vede
il nome; la descrizione sta sotto il piccolo pulsante "info" accanto, che la apre e la richiude. Vale per i
pulsanti dei moduli, per quelli di "Manutenzione" e per il pulsante grande. Non vale per le cose da fare del
Riepilogo (lì il testo è l'avviso) né per i passi della prima installazione (lì la riga sotto è lo stato).
Da sapere: un pulsante senza conferma parte al primo tocco, e adesso che cosa fa lo si legge solo aprendo
"info". I pulsanti che fermano qualcosa di importante chiedono già conferma o dei dati; quelli che lo stack
preme da solo stanno nell'elenco chiuso.

### La sorveglianza: che cosa controlla e che cosa ripara

Ogni cinque minuti (`strumenti/salute.py giro`) e, dal `2.0.0-alfa.15`, con tutti i controlli del "Guard Dog" di
infra-TAK che hanno senso su questo impianto.

**I moduli.** Ognuno come dice la sua scheda. Dopo due giri falliti: email. Il TAK Server ha un controllo in
più (`moduli/nucleo-tak/servizi/guardia.sh`): database che accetta collegamenti, i tre programmi interni
accesi (config, messaging, api), nessun "OutOfMemoryError" nei registri dall'ultimo controllo riuscito e, dalla
`alfa.30`, la parte web che risponde davvero sulla 8443. Nei primi dieci minuti dopo un'accensione non giudica.

**Una porta che si apre non basta** (dalla `alfa.30`). Le porte pubblicate da Docker si aprono sul server anche quando
nel contenitore nessuno ascolta: il "proxy" di Docker accetta il collegamento e lo chiude subito. Il 20/11 in
laboratorio la parte web del TAK Server non era partita, e il controllo del modulo, l'installazione e il rimedio, che
aprivano soltanto la porta, dicevano che rispondeva. Adesso il controllo `tcp` di una scheda conta solo se chi c'è
dietro tiene aperto il collegamento (`salute.porta_con_qualcuno`); per la parte web del TAK Server
`moduli/nucleo-tak/servizi/risponde.py` comincia un collegamento cifrato e, se nel registro della parte web c'è
"APPLICATION FAILED TO START" scritto dopo l'ultima partenza, dice il motivo. Lo usano l'installazione (passo `dopo`),
la guardia e il rimedio "Riavvia il TAK Server", che aspetta anche la parte web.

**Il server** (`strumenti/vigilanza.py`; pagina Sorveglianza, "Controlli del server"):

| Controllo | Quando avvisa |
|---|---|
| Spazio sul disco | 80% (avviso), 90% (errore); posti per i file al 90%; se al ritmo degli ultimi giorni si riempie entro 14 giorni |
| Memoria | memoria di scambio piena al 90% con poca memoria libera, per due controlli di fila |
| Processi fermati per mancanza di memoria | appena succede (contatore del sistema); resta scritto 24 ore |
| Collegamento a internet | tre controlli falliti di fila (1.1.1.1, 8.8.8.8, 9.9.9.9; senza ping) |
| Contenitori dei moduli accesi | uno fermo, uno che il suo controllo interno dà per guasto, uno che riparte di continuo |
| Riavvii del server | un riavvio non chiesto: dice quando, per quanto, e se lo spegnimento è stato ordinato. Resta 24 ore nella pagina Sorveglianza; tra le cose da fare del Riepilogo finché qualcuno preme "Segna come letto" (dal 13/12/2026: vale per tutti, è scritto chi l'ha letto e quando, e un riavvio nuovo torna tra le cose da fare) |
| Orologio | ora non sincronizzata per tre controlli |
| Velocità del disco | oltre 30 ms per scrittura per tre controlli, o oltre 10 ms per tre ore |

Quello che chiede qualcosa compare anche nel Riepilogo, tra le cose da fare, con il suo pulsante.

**Che cosa ripara da sola** (la guardia, `takit_console.py guardia`, dopo ogni giro):

- un modulo con i suoi servizi che **non risponde da tre giri** (un quarto d'ora): preme il suo "Riavvia". Non
  lo fa se il server è sotto sforzo (carico oltre 2 per processore): riavviare un server che non ce la fa lo
  carica di più;
- il **controllo in più** di un modulo che non va da due giri: preme il rimedio della scheda (login: "Riavvia
  l'elenco di utenti e gruppi"; TAK Server: "Riavvia il TAK Server");
- il **disco sopra l'80%**: preme "Libera spazio sul disco" (pagina Sistema), una volta al giorno. Rimuove solo
  residui della costruzione delle immagini, immagini senza nome, registro di sistema oltre 500 MB. Mai dati, database,
  certificati, backup, immagini con un nome.

Sempre con le stesse protezioni: mai nel primo quarto d'ora dopo l'accensione del server, mai a meno di un
quarto d'ora dal rimedio precedente, mai più di tre volte in un giorno per lo stesso guasto (poi un'email:
"serve una persona"), mai mentre la console sta facendo un altro lavoro.

Dal `2.0.0-alfa.16` la guardia è fatta per **non fare danni quando sbaglia**:

- **un controllo deve essere riuscito almeno una volta su questo server** prima che gli si affidi un rimedio
  (voce `provato` in `salute.json`). Un controllo che qui non ha mai detto "a posto" può essere lui a
  sbagliare: la guardia lo dice e non preme nulla;
- **se il guaio è del server, non si riavviano i moduli**: disco oltre il 90%, memoria quasi finita, disco
  quasi bloccato, carico alto, o tre moduli fermi insieme (causa comune);
- **un rimedio per giro**: mai due riavvii nello stesso momento;
- **l'interruttore**: pagina Sorveglianza, azioni delicate, "Disattiva i ripristini automatici". La sorveglianza
  continua a misurare e ad avvisare ma non tocca più nulla, finché non si preme "Riattiva i ripristini
  automatici". Il Riepilogo lo ricorda tra le cose da fare;
- ogni rimedio premuto resta tra le operazioni ("lo stack, automaticamente") e, dove c'è la posta, manda un'email.

**La sicurezza del server** (pagina Sorveglianza, "Sicurezza del server"; dal `2.0.0-alfa.16`). Quattro
controlli che guardano e dicono, a ogni giro, e **non cambiano nulla**: cambiare da soli come si entra in un
server è il modo più rapido per restarne chiusi fuori.

| Controllo | Quando avvisa |
|---|---|
| Ingresso nel server dal terminale | se si entra con una password e il blocco dei tentativi (fail2ban) non è acceso (dalla `alfa.31` conta anche la "tastiera" di PAM, che chiede una password; la cosa da fare porta alla pagina "Accesso al server"). Dalla `alfa.32` una password con il blocco acceso è una scelta, non una cosa da fare: il controllo è verde e lo dice |
| Aggiornamenti di sicurezza del sistema | se il sistema non li installa da solo, o se aspettano da più di tre giorni |
| File con i segreti | se il file dei segreti o quello dell'impianto si possono leggere da qualunque utente (errore) |
| Porte aperte verso internet | se il server ascolta da qualunque indirizzo su porte che le schede dei moduli accesi non prevedono |
| Codice dal telefono per gli amministratori | se da più di un giorno qualcuno amministra senza aver configurato il codice (il login lo fa configurare al primo accesso: finché uno non entra ha solo la password, e per chi amministra i tentativi non hanno limite), o se il codice è rimasto spento dopo un guasto |

**Ogni notte**: scadenze dei certificati, certificato pubblico, e "Controlla il database del TAK Server"
(grandezza: avviso a 25 GB, errore a 40; pulizia ordinaria sopra un milione di righe cancellate da ripulire).

**La pausa degli avvisi.** Pagina Sorveglianza, "Sospendi gli avvisi per due ore": da premere prima di un
lavoro che ferma dei moduli apposta. La sorveglianza continua a misurare e a riparare; trattiene solo la
posta. Alla fine, se qualcosa non va ancora, arriva una email sola. Si chiude prima con "Riaccendi gli
avvisi". Al massimo quattro ore.

**L'allarme esterno** (dalla `alfa.41`, 24/11/2026, come "allarme da fuori"). La sorveglianza gira sul server che sorveglia: se il server si
spegne, resta senza rete o si blocca, non può scrivere a nessuno. Serve qualcuno fuori che si aspetti di sentirlo. A
ogni giro in cui tutto risponde (ogni cinque minuti) il server chiama un indirizzo di un servizio esterno; quando il
servizio non lo sente più, scrive lui a chi amministra. Il meccanismo c'era dalla prima versione (voce `campanello`
dell'impianto, segreto `SORVEGLIANZA_CAMPANELLO`), ma si impostava solo scrivendo due file a mano. Ora, pagina
Sorveglianza:

- **"Configura l'allarme esterno"**: chiede l'indirizzo che il servizio dà (in healthchecks.io il "ping URL"). Deve
  cominciare con `https://`, stare fuori da questo server, e contenere solo i caratteri che il file dei segreti regge.
  Prima di salvarlo lo chiama una volta: se non risponde non cambia niente. L'indirizzo è un segreto: non compare nel
  risultato e la pagina non lo ricorda;
- **"Prova l'allarme esterno"** lo chiama adesso e dice se ha risposto; **"Rimuovi l'allarme esterno"** (azione
  delicata) lo toglie. Si vedono solo quando è impostato.

Nel servizio vanno impostati: chiamata attesa ogni 5 minuti, 15 minuti di tolleranza prima di avvisare. Finché non è
impostato, nel Riepilogo c'è "Allarme esterno non configurato". Il server **non chiama** quando un modulo è
fermo da due giri (allora il servizio avvisa anche lui, oltre all'email della sorveglianza); **chiama lo stesso**
durante una pausa degli avvisi, perché i moduli sono fermi apposta e il server c'è. Se la chiamata non riesce il giro
va avanti e nel Riepilogo compare "Allarme esterno non raggiungibile".

**Avvisi trattenuti mentre lo stack lavora da solo** (dalla `alfa.41`). Quando, dopo un aggiornamento dello stack, la
console rifà da sola delle installazioni, i moduli si fermano apposta per qualche minuto: gli avvisi email si
mettono in pausa da soli (30 minuti per installazione, mai più di 240) e la pausa finisce 6 minuti dopo l'ultima
installazione, il tempo di un giro di sorveglianza. Se alla fine qualcosa non va, la sorveglianza lo scrive, come
dopo ogni pausa. Una pausa messa da chi amministra non si tocca: se è più lunga resta, se è più corta torna alla fine.
Nel Riepilogo questa pausa non è una cosa da fare: lo dice la riga "Reinstallazione automatica di ...".

**Il collaudo del server** (dalla `alfa.42`, 25/11/2026). Pagina Sistema, "Esegui il collaudo del server"
(`moduli/sistema/azioni/collaudo.sh`, che lancia `strumenti/collaudo.py`). Fa, in fila e senza cambiare niente di
importante: 1) chiede a ogni modulo in uso se risponde, come fa la sorveglianza; 2) riporta i controlli del server
dell'ultimo giro di sorveglianza (disco, memoria, certificato, ingresso dal terminale); 3) preme uno dopo l'altro i
pulsanti di prova dei moduli in uso, quelli che nella scheda hanno `"collaudo": true` (oggi: schede, allarme
esterno, email di prova, backup e sua verifica, elenco di utenti e gruppi, scadenze dei certificati e database del TAK
Server, collegamenti del portale e dei flussi, Hub di ICARO, federazione, rete radio); 4) elenca quello che non può provare
da solo. Una prova che non passa non ferma le altre. Il verdetto è una riga ("Collaudo superato" o "collaudo NON
superato: N anomalie"), seguita dalle anomalie e dai punti da verificare; il file
`takit-collaudo.txt`, con tutto quello che ogni prova ha scritto e senza segreti, si scarica anche quando il
collaudo non passa. Limiti: 55 minuti per le prove (il pulsante ne ha 60); ogni prova ha il tempo del suo pulsante.
Le prove ricevono `TAKIT_COLLAUDO=1`: l'allarme esterno lo usa per segnalare "non configurato" come punto da
verificare e non come errore.

### L'accesso al server dal terminale (dalla `alfa.31`)

Pagina **"Accesso al server"** (gruppo Sistema, modulo `accesso-server`, `moduli/accesso-server/azioni/accesso.py`). Il
blocco dei tentativi (dalla `alfa.32`) e le chiavi dell'amministratore (root) al posto della password, senza terminale.
Cambia solo tre cose: il file delle chiavi di root (`AuthorizedKeysFile`, di solito `/root/.ssh/authorized_keys`) e due
file suoi, `/etc/ssh/sshd_config.d/00-takit-accesso.conf` e `/etc/fail2ban/jail.d/takit-ssh.local`.

- **"Attiva il blocco dei tentativi"** (dalla `alfa.32`, scelta del 21/11: si resta con la password e si
  aggiunge fail2ban). Se fail2ban manca lo installa dai pacchetti di Ubuntu (`apt-get install fail2ban python3-systemd`,
  aspettando fino a cinque minuti se gli aggiornamenti automatici tengono occupato apt). Scrive la prigione `sshd` in
  `takit-ssh.local` (i `.local` vengono dopo `defaults-debian.conf`): porta di ssh letta da `sshd -T`, registro di
  sistema (`backend = systemd`, `journalmatch` per `ssh.service`, `sshd.service`, `sshd` e `sshd-session`), 5 errori in
  10 minuti, un'ora di blocco che cresce a ogni recidiva fino a una settimana (`bantime.increment`), mai 127.0.0.1.
  Poi `fail2ban-client -t`, `systemctl enable` e `restart fail2ban.service`, e aspetta che `fail2ban-client status sshd`
  risponda. Se un passo non torna, rimette il file di prima. Un blocco chiude solo la porta di ssh: la console resta
  raggiungibile.
- **"Rimuovi tutti i blocchi"**: `fail2ban-client unban --all`, per chi si è bloccato da solo sbagliando la password.
- **"Disattiva il blocco dei tentativi"** (azione delicata): `enabled = false` nel file della console; fail2ban resta.

- **"Crea una chiave per entrare nel server"** (nome, password della chiave). `ssh-keygen` crea una chiave ED25519 nella
  cartella di preparazione della console; la password gli arriva dall'ambiente attraverso `azioni/frase.sh`
  (`SSH_ASKPASS` con `SSH_ASKPASS_REQUIRE=force`, OpenSSH 8.4 o più recente), mai dalla riga di comando. Prima di
  consegnarla la riapre: con la password deve ridare la stessa chiave, senza no (un `ssh-keygen` che non ha preso la
  password viene scoperto qui, e non si consegna niente). La parte pubblica entra in fondo al file delle chiavi con il
  commento `takit:<nome>:<AAAA-MM-GG>`; le righe che c'erano restano, e quella di prima resta accanto
  (`authorized_keys.takit-prima`). La privata si scarica una volta sola (`chiave-<nome>`, 15 minuti). Il risultato dice
  come si usa dal computer (`ssh -i FILE root@<dominio>`) e dal telefono, e le impronte con cui il server si presenta.
- **"Mostra le modalità di accesso"** (fino alla `alfa.31` "Mostra le chiavi"): password sì o no, le password sbagliate nelle
  ultime 24 ore, il blocco dei tentativi (acceso o no, chi è bloccato, quanti tentativi ha contato), le chiavi (quelle
  create qui con nome e giorno, le altre come "messa fuori dalla console"), l'ultimo ingresso con ognuna, gli ultimi
  cinque ingressi. Il registro è quello di sistema (`journalctl -t sshd -t sshd-session`, righe `Accepted ...`).
- **"Rimuovi una chiave"**: solo una creata qui. Non toglie l'ultima se la password è spenta.
- **"Disattiva l'accesso con la password"** (azione delicata). Lo fa solo se nel registro c'è, negli ultimi 30 giorni, un
  ingresso come root con una delle chiavi che ci sono adesso: chi preme ha già provato che la chiave funziona. Scrive
  `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, `PermitRootLogin prohibit-password` nel file `00-`,
  che sshd legge prima di `50-cloud-init.conf` (sui server nati con una password è lui che la accende; in sshd vale il
  primo valore). Poi: `sshd -t`; `sshd -T -C user=root,...` per vedere che la password è davvero spenta (un'altra
  impostazione che la tiene accesa non si scavalca); `systemctl try-reload-or-restart ssh.service`; un collegamento
  di prova da 127.0.0.1 che non prova nessuna chiave né password e si fa dire con che cosa potrebbe continuare. Se a
  un passo qualcosa non torna, rimette com'era. Chi è già collegato resta collegato.
- **"Riattiva l'accesso con la password"** (azione delicata): toglie il file della console e fa rileggere. Una
  password spenta da un'altra impostazione non la tocca.
- Il controllo del modulo, ogni cinque minuti, dice in una riga come si entra (con la password, con o senza blocco
  dei tentativi; oppure solo con una chiave); è un errore se la password è spenta e non c'è nessuna chiave (dal
  terminale non entrerebbe nessuno). Guarda e basta: se `/run/sshd` manca (Ubuntu accende ssh dal socket al primo
  collegamento) dice che ssh non è ancora partito. I pulsanti invece la creano, come fa il servizio di ssh.

Se si perdono tutte le chiavi: questa pagina, "Riattiva l'accesso con la password"; se anche la console non si apre,
la console del fornitore (Hetzner: "Console" nel pannello del server) fa entrare con la password di root, che sshd
non riguarda. La sorveglianza continua solo a guardare: i cambi li fa chi amministra, con questi pulsanti.

### Le misure del server

Le legge `strumenti/misure.py` a ogni richiesta della pagina, da file che ogni utente può leggere (`/proc`,
`/sys/fs/cgroup/system.slice/docker-<id>.scope`, `/run/reboot-required`): chi serve la pagina non è
amministratore e non parla con Docker. Quanto lavorano processori e contenitori è la differenza tra due
richieste (di solito 30 secondi). I nomi dei contenitori li scrive chi lavora, ogni volta che rifà lo stato,
in `<lavoro>/pubblico/contenitori.json`. Le misure non fanno ridisegnare la pagina: un riquadro aperto resta aperto.
Soglie: processori in rosso quando il carico degli ultimi 5 minuti supera il numero dei processori; memoria
quando ne resta meno dell'8%; disco dal 90% (giallo dall'80%).

Il pallino accanto a un modulo è verde se risponde, rosso se non risponde o se l'ultima operazione è fallita,
grigio se la sua scheda non dice come misurarlo. La misura è la stessa della sorveglianza: la fa
`strumenti/salute.py`, leggendo la voce `controllo` di ogni scheda. In cima al Riepilogo c'è il conto.

## Installare un modulo dalla console

Ogni modulo che ha i suoi servizi si installa dalla sua pagina, con il pulsante "Installa". La console non
lo lascia premere finché non sono installati i moduli da cui dipende, o finché mancano i segreti che deve
dare l'amministratore, e dice che cosa manca. Dopo l'installazione compaiono, sotto "Manutenzione",
"Riavvia", "Mostra il registro", "Mostra solo gli errori" e "Aggiorna l'installazione" e, tra le azioni delicate,
"Spegni". Ogni operazione tocca solo quel modulo.

**"Mostra solo gli errori"** (dalla `alfa.33`, `motore.py modulo --fai errori`): le righe di errore delle ultime 24
ore, da tutto quello che il modulo scrive: l'uscita dei suoi contenitori (`docker compose logs --since 24h
--timestamps`) o il registro di systemd, e i file di registro che la scheda nomina (`servizi.registri`, formato 12: il
TAK Server scrive i suoi errori in `takserver-*.log`, non nell'uscita del contenitore; di ogni file si leggono gli
ultimi 8 MB, e un collegamento che porta fuori dai dati del modulo non si segue). Un errore è una riga con un livello
o una parola di errore (`ERROR`, `FATAL`, `PANIC`, `CRITICAL`, `SEVERE`, eccezioni, `"level": "error"`), non le righe
che dicono "error: null" né le righe di una pila di Java (`at ...`). Le righe uguali, a parte numeri e ore, diventano
una con quante volte si è ripetuta; si vedono le 40 più recenti, le ultime in fondo. Un'ora senza fuso vale UTC
(quella dei contenitori). Non cambia nulla.

Questi pulsanti non stanno nelle schede: la console li mette da sola su ogni modulo che ha la voce `servizi`,
quindi anche su un modulo aggiunto con un'estensione. Un modulo non installato, spento apposta o non ancora
fornito dallo stack non viene misurato e non fa partire avvisi.

### Moduli necessari e moduli aggiuntivi

Chi è aggiuntivo lo dice il profilo del server (voce `aggiuntivi`, vedi `contratto-moduli.md`); tutti gli
altri moduli del profilo sono necessari. La differenza, per chi amministra:

| | Necessario | Aggiuntivo |
|---|---|---|
| Quando si installa | Con la prima installazione | Solo se serve, dal "Catalogo dei moduli" |
| Si può spegnere | Sì | Sì |
| Si può disinstallare | No | Sì: "Disinstalla", tra le azioni delicate della sua pagina |

**"Disinstalla"** (`motore.py modulo --fai disinstalla`) ferma e toglie i soli contenitori di quel modulo
(`docker compose rm --stop --force`: mai `down`, che toglierebbe la rete di tutti), lo cancella dall'elenco
degli installati, riscrive il file dell'ingresso e quello del login senza di lui e fa rileggere l'ingresso.
**I dati restano** in `<dati>/<modulo>`, con le risposte date all'installazione: reinstallandolo li ritrova.
Si rifiuta se il modulo è necessario, o se serve a un altro modulo installato (dice quale). Nel file per il
login la pagina di un modulo aggiuntivo non installato è scritta con `state: absent`: Authentik la toglie se
c'è, altrimenti non fa nulla (letto sul sorgente di Authentik 2026.8.3; **non ancora provato con un Authentik
vero**, perché oggi nessun modulo aggiuntivo ha una pagina protetta e quelle righe non vengono scritte).

**"Elimina i dati residui"** (dalla `alfa.33`, `motore.py modulo --fai cancella-dati`), tra le azioni delicate di
un modulo aggiuntivo **disinstallato** che ha lasciato dei file in `<dati>/<modulo>` (la pagina dice quanto pesano;
una cartella vuota non conta). Toglie quella cartella, e niente altro: restano i segreti del modulo e le risposte
date all'installazione, che una nuova installazione riusa partendo da dati vuoti. Si rifiuta per un modulo
necessario, per uno installato, se Docker vede ancora i suoi contenitori, e se la cartella è un collegamento che
porta fuori dai dati dello stack. Non si torna indietro, se non da un backup fatto quando era installato.

Un modulo necessario dipende solo da moduli necessari: lo controlla `controlla.py`, perché un modulo
aggiuntivo su un server può non esserci.

### Posta e backup: aggiuntivi che non si installano

Posta e backup fanno parte dello stack (sono programmi di `strumenti/`, senza contenitori), ma il sistema si
usa anche senza: sul server centrale il profilo li mette tra gli aggiuntivi (richiesta del 19/11).
Non c'è niente da installare o disinstallare: sono **in uso** oppure no (`impianto.in_uso`).

| | In uso quando | Come si mette in uso | Come si toglie |
|---|---|---|---|
| Posta di servizio | il file dell'impianto ha la voce `posta` | "Configura la posta" (prova prima di salvare) | "Disattiva la posta": toglie la voce e i due segreti del fornitore |
| Backup | il file dell'impianto ha la voce `copie`, senza `"attive": false` | "Attiva i backup" | "Disattiva i backup": scrive `"attive": false`; cartella, numero di copie e archivio restano, e restano le copie già fatte |

Su un server nuovo `installa.sh` scrive la voce `copie`: **i backup partono accesi**, la posta no (servono i
dati del fornitore). Un pezzo non in uso non viene misurato, non fa partire avvisi e non è segnato in rosso;
al suo posto il Riepilogo mostra un avviso che indica che cosa si perde. Fino alla 2.5.0 c'era in questa tabella anche
ICARO ("Collega ICARO"): vedere più sotto. Le operazioni notturne lanciano `copie.py copia --da-solo`, che a backup spenti non
fa nulla; il pulsante "Esegui un backup ora" funziona sempre. La sorveglianza lavora anche senza posta: misura
e mostra, ma l'avviso resta nella console.

Nella pagina di un pezzo così il pulsante con `id` `attiva` c'è solo quando non è in uso, quello con `id`
`disattiva` solo quando lo è: sono i due nomi riservati a questo (vedi `contratto-moduli.md`).

**I canali si scelgono da un elenco** (`2.4.0`, 9/12/2026). Dove un pulsante chiede dei canali del TAK Server la
pagina mostra una casella per ogni canale che esiste (i gruppi `tak_` del portale, riletti dal login a ogni giro di
guardia: un gruppo appena creato compare entro cinque minuti) e una riga per scriverne uno che non c'è ancora. Se
l'elenco non si sa, resta la riga da scrivere di prima. "Certificato per i gateway in ascolto" della rete radio
accetta più canali e ritrova segnati quelli dell'ultima volta riuscita: per cambiarli si ripreme. La prima volta
dopo l'aggiornamento non c'è niente di segnato, anche se un canale era già stato dato: la console comincia a
ricordare da adesso. Gli altri pulsanti che chiedono **un** canale (certificato di un programma, Node-RED) restano
con la riga da scrivere.

**Il codice per chi amministra e il limite alle password sbagliate** (`2.3.0`, 7/12/2026). Presi da infra-TAK come
idee (la sua impostazione "Hardened" e fail2ban), fatti con quello che Authentik ha già:

- **Codice dal telefono**: chi sta nel gruppo "authentik Admins" (chi entra nella console e amministra il portale)
  dà, dopo la password, un codice a sei cifre da un'app sul telefono. Chi non l'ha ancora lo configura al primo
  accesso: il login mostra un QR da inquadrare con l'app. Chi non amministra entra come prima, con la sola password;
  l'elenco del TAK Server e i telefoni (con il loro certificato) non cambiano. File `takit-codice.yaml`
  (`motore.blueprint_del_codice`): il passo di fabbrica del secondo fattore resta per tutti; uno in più, subito
  dopo, lo fa configurare a chi amministra e non l'ha ancora.
- **Troppe password sbagliate**: dopo 5 per lo stesso nome il login si ferma per quel nome, per 30 minuti al massimo
  (contati dal primo errore, non dall'ultimo), anche con
  la password giusta (chi è entrato da poco ha qualche tentativo in più: ogni accesso riuscito ridà un punto, fino a
  5) (file `takit-tentativi.yaml`, `motore.blueprint_dei_tentativi`). Per nome e non per indirizzo:
  con il relay tutti arrivano dallo stesso indirizzo. Non per chi amministra: lo protegge il codice, e così nessuno lo
  può chiudere fuori sbagliando apposta la password con il suo nome.
- **Pulsanti della pagina Login unico**: "Rimuovi il codice di un utente" (telefono perso o cambiato: al prossimo
  accesso ne configura uno nuovo); "Disattiva il codice per gli amministratori", solo per un guasto (scrive
  `"secondo_fattore": false` nel file dell'impianto; chi ha già un codice lo dà comunque, finché non gli si toglie);
  "Riattiva il codice per gli amministratori". Il lavoro lo fa `strumenti/codice.py`.
- **Se non entra più nessun amministratore**: dal terminale del server si riapre l'accesso diretto della console
  (`takit_console.py apri-accesso`), e da lì si preme "Rimuovi il codice di un utente". L'accesso diretto non chiede
  il codice: va richiuso appena finito.
- Il risultato dell'installazione del login ha la parte "Codice per chi amministra": se è applicato, chi amministra
  e chi ha già il codice, e il limite alle password sbagliate.

**La posta del login e del portale** (`2.2.0`, 5/12/2026). In infra-TAK c'è l'opzione che passa la posta ad
Authentik ("so recovery emails ... use the same relay") e "se la impostiamo possiamo usare il servizio di reporting
anche di tak portal". Login e portale mandano email da soli, ognuno con le sue impostazioni: lo stack scrive in tutti
e due quella della pagina "Posta di servizio", senza programmi in più sul server (infra-TAK passa da un Postfix
locale; qui si va diretti al fornitore, con il collegamento cifrato).

- **Login (Authentik)**: le impostazioni arrivano dal file dei servizi (`AUTHENTIK_EMAIL__*`, sul server e sul
  lavoratore; Authentik controlla il certificato del fornitore). Con la posta, il motore scrive per Authentik il
  flusso di **"Password dimenticata?"** (`takit-recupero.yaml`, vedi `motore.blueprint_del_recupero`) e il suo
  collegamento nella pagina del login; senza, lo toglie. È il flusso d'esempio di Authentik con quattro differenze:
  chi è stato disattivato non si riattiva cliccando il collegamento (nell'esempio sì: `activate_user_on_success`),
  finisce con l'uscita, la password nuova segue le regole di partenza di TAK Portal (12 caratteri, maiuscola,
  minuscola, numero, simbolo), testi ed email in italiano (`moduli/identita/servizi/email`). A un nome che non c'è
  risponde come agli altri e non manda niente; al massimo 5 email ogni 5 minuti per utente. Il collegamento
  dell'email vale 30 minuti e una volta sola: aprendolo, Authentik chiede di premere "Continua" (è suo: così i
  programmi che aprono da soli i collegamenti delle email, come certi antivirus, non lo consumano). Il risultato
  dell'installazione ha la parte "Posta del login" (si presenta al fornitore senza mandare niente); il pulsante
  "Invia un'email di prova dal login" ne manda una vera a chi riceve gli avvisi, subito, dal lavoratore del login
  (il contenitore che manda le email di "Password dimenticata?"). Se il fornitore dice di no, si dice perché in
  parole: nome utente e chiave, indirizzo che manda, certificato (scaduto, per un altro nome, firmato da chi il login
  non conosce), nome del server, porta.
- **Portale (TAK Portal)**: `impostazioni.py` scrive le voci di trasporto (`SMTP_*`, `EMAIL_PROVIDER`) sempre come
  quelle dello stack, e `EMAIL_ENABLED` a `true` solo quando il trasporto cambia: dopo, l'interruttore è di chi
  amministra il portale. Le altre voci della posta (copie, avvisi sui gruppi) restano sue. Tolta la posta dallo
  stack, si toglie dal portale solo se quella che c'è è ancora quella messa dallo stack (un segno fuori dalla cartella
  del portale, `posta-del-portale.json`). "Controlla i collegamenti del portale" dice anche com'è la sua posta, con
  la sua stessa libreria (nodemailer), senza mandare niente. TAK Portal non controlla il certificato del fornitore
  (scelta sua, dichiarata nel codice): lo stack lo usa così com'è.
- **Quando la posta cambia o si toglie** la console rifà da sola l'installazione di login e portale
  (`posta.CHI_LA_PRENDE_INSTALLANDOSI`, come dopo un aggiornamento dello stack: "lo stack, automaticamente", avvisi in pausa).
  Il login si ferma un paio di minuti.

### I backup fuori dal server, e la loro chiave

Dal `2.0.0-alfa.18`. Un backup che resta sul server non protegge dal guasto più probabile: il disco, o il server
intero. E un backup portato fuori non serve a niente se la chiave che lo cifra c'è solo sul server. Per questo
il Riepilogo, finché i backup sono accesi, ricorda le due cose che mancano:

- **"Backup presenti solo su questo server"**: pagina Backup, "Configura l'archivio esterno". Chiede
  indirizzo, contenitore, identificativo e chiave segreta di un archivio S3 (Cloudflare R2 o simili) e, prima di
  salvare, lo prova davvero: manda un file, lo riscarica e lo confronta, lo cancella. Se un passo non riesce non
  cambia niente. La chiave segreta va tra i segreti del server e non compare nei risultati.
- **"Chiave dei backup senza copia esterna"**: "Scarica la chiave" (dalla riga del Riepilogo, con
  conferma; nella pagina Backup sta tra le azioni delicate). Consegna, una volta sola, un file con la chiave e
  le istruzioni per riaprire un backup a mano con `gpg`. La console ricorda di averla consegnata; se la chiave
  cambia, lo richiede.

Nell'archivio le copie di ogni server stanno nella sua cartella, `copie/<dominio>/`: due server che usano lo
stesso archivio non si toccano. Lì ne restano le ultime 30 (sul server il numero lo dice la voce `tieni`).
"**Verifica l'ultimo backup**" riapre l'ultima copia del server e, se c'è un archivio, **scarica davvero**
l'ultima copia che c'è lì e la riapre: è quella che serve il giorno che il server non c'è più.

Come preparare l'archivio su Cloudflare (una volta, dal sito di Cloudflare):
1. R2, "Create bucket": un contenitore solo per questi backup (per esempio `takit-lab-backup`).
2. R2, "Manage R2 API Tokens", "Create API token": permesso "Object Read & Write", **solo su quel contenitore**.
   Cloudflare mostra una volta sola "Access Key ID" e "Secret Access Key": vanno scritti nella console, non
   altrove.
3. Nella pagina del contenitore, "Settings": l'indirizzo "S3 API" senza il nome del contenitore in fondo.

### ICARO: l'Hub entra con il login unico

L'Hub di ICARO gira su questo server con il modulo "Hub di ICARO" (dalla 2.5.0). Fino
alla 2.5.0 c'era anche un modulo "ICARO" per collegare al login un Hub che gira altrove: tolto il 12/12/2026 (richiesta: 
"il modulo ICARO lo eliminiamo del tutto"). Il suo programma è rimasto, dentro l'Hub
(`moduli/hub-icaro/servizi/icaro.py`, preso da `collega-icaro.sh` di Takit-admin e provato il 15-16/11/2026
sull'Authentik vero), con due comandi:

- **`collega`**, lanciato da "Installa" e da "Aggiorna l'installazione" dell'Hub: crea o rimette a posto nel login, con
  la chiave della gestione (`IDENTITA_TOKEN_GESTIONE`), il fornitore OpenID "ICARO" (ritorno solo verso l'Hub),
  l'applicazione "icaro" con l'icona presa dall'Hub, la regola "Allow ICARO" (entra chi ha almeno un canale, cioè un
  gruppo `tak_`, e chi amministra TAK Portal; vale da sola anche per le agenzie future) e la mappa "ICARO: ruoli di
  TAK Portal" (ambito `icaro`: i gruppi, due segni fissi per chi amministra, tutti gli attributi che TAK Portal ha
  scritto sull'utente nel campo `tak_portal`). Non crea gruppi. Scrive la voce `icaro` nell'impianto. I codici per
  l'Hub (le righe `ICARO_OIDC_*`, con il segreto) vanno in `<dati>/hub-icaro/login.env`, mai sullo schermo.
  Rilanciarlo non fa doppioni e non cambia il segreto.
- **`scollega`**, lanciato quando si disinstalla l'Hub (`servizi/togli.sh`, prima che il motore tolga i
  contenitori): toglie applicazione, icona, regola e mappa; i gruppi restano.

Ruoli: amministratore globale di TAK Portal -> `admin` di ICARO; amministratore di agenzia (`authentik-...-AgencyAdmin`)
-> `superuser`; gli altri -> il ruolo scelto all'installazione. Un ripristino porta il collegamento con il database del
login, e la voce `icaro` se il server non ce l'ha.

### Federazione con altri server TAK

Dalla `2.0.0-alfa.25` (20/11: "sicuramente dobbiamo implementare la federazione"). Due server TAK
federati si scambiano i dati dei canali scelti: posizioni, chat, oggetti, missioni. È la federazione del TAK Server
(guida ufficiale, capitolo 12), **versione 2 sulla porta 9001**, con certificato da tutte e due le parti. Il modulo
"Federazione" è un aggiuntivo che non si installa: si accende e si spegne. Pagina Federazione:

- **"Attiva la federazione"** (pulsante grande, con la conferma che si apre sotto): **a TAK Server fermo** scrive in
  `CoreConfig.xml` `enableFederation="true"` e, nella voce `<federation-server>`, versione 2 sulla 9001 (`v2enabled`,
  `v2port`, `v1enabled="false"`), il deposito del server con il nome vero e quello delle autorità della federazione
  (`fed-truststore.jks`); poi lo riaccende e aspetta. Se non torna a rispondere rimette la configurazione di prima.
  Poi aspetta che la porta 9001 si presenti con il certificato del server, e **toglie dalla federazione le autorità di
  questo stesso server**: lo script ufficiale della radice le mette in `fed-truststore.jks`, e con loro qualunque
  dispositivo arruolato qui potrebbe presentarsi sulla 9001 come server federato. Scrive nell'impianto `"federazione":
  {"accesa": true, ...}`. Due-cinque minuti in cui i telefoni si scollegano e rientrano da soli.
- **"Mostra i server federati"** (fino al 13/12/2026 "Server federati"): per ogni server federato le autorità di cui ci si fida, i canali, chi si collega a chi e se è
  collegato adesso (con il motivo, in parole, se il collegamento non riesce). Dice anche quello che nel TAK Server è
  stato cambiato dalla sua pagina di amministrazione (canali diversi, autorità o collegamenti che lo stack non conosce),
  e se da un server federato si sono presentati più certificati diversi. Non cambia niente.
- **"Scarica i dati per la federazione"** (fino al 13/12/2026 "Dati di questo server per la federazione"): lascia da scaricare `federazione-<dominio>.pem`, da dare
  all'amministratore dell'altro server (anche per email: non contiene segreti). Dentro: indirizzo e porta, le impronte
  SHA-256 e le autorità di questo server, **prima quella che firma il certificato del server** (l'intermedia): un TAK
  Server senza lo stack, nella sua pagina "Manage Federate Certificate Authorities", legge solo il primo certificato di
  un file, e basta quello.
- **"Aggiungi un server federato"**: un nome (per esempio `nodo-campo`), le autorità dell'altro server (si incolla il
  testo o si sceglie il file, anche binario; tipo di campo `certificato`), i canali da condividere (tipo di campo
  `canali`) e la direzione (`entrambe`, `manda`, `riceve`). Le autorità entrano nella federazione attraverso l'API del
  TAK Server, **una per volta** (il TAK Server ne legge una sola per file caricato); i canali si scrivono **per
  autorità** (voce `federateCA`), così valgono già al primo collegamento. Rifiuta: un certificato che non è di
  un'autorità (un server, un telefono), l'autorità di questo stesso server, un'autorità già di un altro server federato,
  un'autorità scaduta. Un canale che il TAK Server oggi non conosce è un avviso.
- **"Avvia il collegamento a un server federato"** (da una sola delle due parti: quella che raggiunge l'altra; un nodo da campo, che
  da internet non si raggiunge, si collega al centrale): il nome e l'indirizzo dell'altro. **L'indirizzo deve essere il
  nome scritto nel certificato dell'altro server** (con lo stack `takserver.<il suo dominio>`), mai il numero IP: il
  TAK Server, quando si collega, controlla il nome come un browser. Prima di scrivere il collegamento lo stack guarda
  con quale certificato si presenta l'altro server (`openssl s_client`, senza fidarsi): se il nome non è quello scritto,
  o se l'autorità che lo firma non è quella aggiunta, si ferma e dice perché. Se adesso non risponde lo scrive lo
  stesso: il TAK Server riprova ogni 30 secondi, per sempre.
- **"Modifica i canali di un server federato"**: i canali per autorità e anche quelli del collegamento già registrato
  (il TAK Server dà i canali dell'autorità solo al primo collegamento; quelli dopo li cambia lo stack, e valgono
  subito).
- **"Rimuovi un server federato"** e **"Disattiva la federazione"** (azioni delicate). Spenta, autorità, canali e
  collegamenti restano scritti nel TAK Server e ripartono se la si riaccende.

**Il deposito delle autorità della federazione non resta mai vuoto** (dalla `alfa.30`). Il TAK Server usa
`fed-truststore.jks` anche per un connettore della sua parte web (8444): con il deposito vuoto la parte web non parte
("the trustAnchors parameter must be non-empty"), e con lei la pagina di amministrazione (8443), l'arruolamento (8446) e
il portale; i telefoni già collegati (8089) continuano. Il 20/11 in laboratorio "Attiva la federazione" (alfa.25) aveva
tolto l'autorità di questo stesso server, che era l'unica: alla ripartenza dopo, la parte web non è partita. Adesso,
prima di togliere un'autorità (accendendo, o togliendo un server federato), nel deposito si mette un **segnaposto**:
`certs/files/takit-segnaposto-federazione.pem`, un'autorità fatta su questo server la cui chiave si butta appena fatta,
quindi non fa entrare nessuno. "Mostra i server federati" non lo conta tra le autorità sconosciute. Un server con il deposito già
vuoto si ripara con "Aggiorna l'installazione" del TAK Server: la preparazione lo trova vuoto, ci mette il segnaposto
(con keytool, nel contenitore dell'immagine del TAK Server, senza rete) e lo fa ripartire.

Il controllo del modulo (ogni 5 minuti, solo quando è accesa) guarda che `CoreConfig.xml` dica ancora accesa e che la
porta 9001 si presenti con il certificato del server. Non guarda se i server federati sono collegati: per un nodo da
campo il collegamento che va e viene è normale. La porta 9001 la pubblica sempre il TAK Server (scheda e file dei
servizi del modulo TAK Server); a federazione spenta dentro non ascolta nessuno. Va aperta anche nel firewall del
fornitore, se c'è.

**Se la porta 9001 non risponde** (dalla `alfa.28`, visto in laboratorio il 20/11: "sulla porta 9001 rifiuta il
collegamento" con la federazione accesa). La causa più probabile era un contenitore del TAK Server creato prima della
`alfa.25`: la porta pubblicata è scritta nel contenitore quando nasce, e un riavvio (`docker stop` e `start`, come fa
"Accendi") non la aggiunge. Adesso i pulsanti dicono quale delle tre è: il contenitore **non pubblica** la 9001 (va
rifatto: TAK Server, Manutenzione, "Aggiorna l'installazione"); la porta è pubblicata ma **dentro il TAK Server non
ascolta** (la sua federazione non è partita: con le righe del suo registro che ne parlano); dentro ascolta ma **dal
server non ci si arriva** (firewall). "Attiva la federazione" rifà da solo il contenitore che non pubblica la porta,
con il motore come "Aggiorna l'installazione", e se alla fine la porta non risponde non dice più "accesa": lo dice come
errore, con il motivo.

Limiti del TAK Server da sapere: mentre il collegamento manca, posizioni e chat non vengono recuperate; al ritorno si
riallineano le missioni (Data Sync) delle ultime 12 ore. Chi ha un certificato firmato da un'autorità aggiunta può
presentarsi come server federato e ricevere i canali scelti per lei: si federa solo con server di cui ci si fida (per
questo "Mostra i server federati" dice quanti certificati diversi si sono presentati).

Un ripristino porta la federazione con i dati del TAK Server (configurazione e certificati) e, dal backup, anche la voce
`federazione` dell'impianto.

### Ripristinare un backup

Dalla `2.0.0-alfa.23`. Un backup che non si è mai rimesso non è provato. Nella pagina Backup:

- **"Mostra i backup"**: quelli che ci sono su questo server, quello caricato dalla console (dalla `alfa.26`) e quelli
  nell'archivio fuori dal server (gli ultimi 15 per posto), con data e grandezza, e il nome da scrivere per
  rimetterne uno. Non cambia niente.
- **"Ripristina un backup"** (tra le azioni delicate): chiede quale backup (`ultimo`, oppure il nome, per esempio
  `takit-20261120-034000`) e **la chiave dei backup**, quella scaricata con "Scarica la chiave dei backup". La chiave
  si chiede anche sullo stesso server: è la prova che quella conservata altrove è giusta, e il giorno che serve
  davvero non è il momento di scoprire che non lo è. Si può incollare anche con `COPIE_CHIAVE_CIFRATURA=` davanti.
  Il pulsante può lavorare fino a 90 minuti (voce `minuti_massimi` della scheda, formato 9).

Vale in due casi, con lo stesso pulsante:
1. **Lo stesso server**, con i moduli installati: un dato cancellato per sbaglio, un aggiornamento andato male.
2. **Un server nuovo con lo stesso dominio**, quando quello di prima è perso: si installa lo stack con `installa.sh`
   rispondendo **sì** alla domanda sul ripristino di un backup (dalla `2.9.1`),
   si entra dall'accesso diretto, si imposta l'archivio fuori dal server con i dati di prima **oppure** si carica il
   backup dal proprio computer ("Carica un backup", dalla `alfa.26`), si carica il pacchetto del TAK Server (lo
   stesso file di prima: lo stack non lo conserva), e si preme "Ripristina un backup" **senza installare prima i
   moduli**: li installa il ripristino. Prima va spostato il nome nel DNS sul server nuovo.

Che cosa fa, nell'ordine (`strumenti/ripristino.py`):
1. Trova il backup (prima su questo server, poi quello caricato dalla console, poi nell'archivio), lo scarica se serve,
   lo riapre con la chiave scritta.
2. **Controlla tutto prima di toccare qualcosa**, e se qualcosa non va lo dice e si ferma: stesso dominio e stesso
   profilo; backup completo; fatto con uno stack non più nuovo di questo; fatto dalla `alfa.23` in poi (i backup di
   prima non dicono quali moduli erano installati e con quali versioni); moduli che questo stack conosce; ogni dato
   esportato con il suo file `rimetti`; lo stesso pacchetto del TAK Server; **nessun modulo già installato qui con
   segreti diversi da quelli del backup** (dopo non ripartirebbe: su un server nuovo si rimette prima di installare);
   spazio sul disco per i dati e per i database caricati accanto a quelli di prima.
3. Se su questo server c'è qualcosa di installato, fa **un backup di com'è adesso**: il risultato dice il suo nome, ed
   è la strada per tornare indietro (rimettere quello).
4. Mette in pausa gli avvisi email (al massimo 100 minuti; una pausa più lunga messa da chi amministra resta).
5. Rimette i segreti, le versioni dei moduli e le risposte date all'installazione come nel backup. Le impostazioni
   scritte a mano (posta, archivio fuori dal server, campanello) restano quelle di questo server, se le ha: sono
   quelle che funzionano adesso; altrimenti prende quelle del backup. Da quel momento i backup si cifrano con la
   chiave scritta.
6. Un modulo alla volta, nell'ordine di accensione: se su questo server non c'è lo installa (con la versione del
   backup); lo spegne; rimette prima i database (ognuno con il file `rimetti` della sua scheda: carica il backup in un
   database nuovo e lo scambia con quello di prima **solo se il caricamento è riuscito**), poi cartelle e file
   (quelli di prima restano accanto, `.prima-del-ripristino`, finché il modulo non è ripartito); lo reinstalla, così
   riparte con dati, segreti e versioni del backup. Se un database non si carica, i file di quel modulo non si
   toccano e il modulo riparte com'era: metà e metà sarebbe peggio. Un modulo che non riesce non ferma gli altri.
7. Riscrive gli indirizzi dei moduli, toglie la pausa degli avvisi, dice in breve com'è andata e che cosa fare per
   quello che non è andato.

Un modulo installato qui e non nel backup resta com'è (il risultato lo dice: quello che ha creato nel TAK Server o nel
login dopo il backup non c'è più). Copie, verifiche e ripristini lavorano uno alla volta (blocco `.in-uso` nella
cartella delle copie): la copia di notte, se trova un ripristino in corso, salta un giro.

Che cosa si vede durante il ripristino: **i moduli sono spenti per qualche minuto**, compresi l'ingresso e il login,
quindi la console aperta dal login perde la pagina. Il lavoro va avanti lo stesso. Meglio seguirlo dal secondo
accesso, se è ancora aperto; altrimenti aspettare e ricaricare la pagina: si entra con gli utenti e le password del
backup. I telefoni non devono rifare niente: autorità e certificati sono quelli di prima.

Da sapere:
- La copia di ogni notte non si fa su un server su cui non è installato nessun modulo: un backup vuoto, nell'archivio
  accanto a quelli del server di prima con lo stesso dominio, sarebbe "l'ultimo". "Esegui un backup ora" lo fa
  comunque; il ripristino rifiuta un backup senza moduli.
- I file dei moduli tornano dei loro proprietari: dalla `alfa.23` il backup li conserva (Node-RED, il portale, il TAK
  Server leggono i loro dati con un utente loro).
- Non si rimette un backup su un server con un altro dominio: certificati e indirizzi portano quel nome. Passare a un
  altro dominio è un'altra cosa (il passaggio del server takit allo stack).
- Il dominio nel DNS, il pacchetto del TAK Server e le chiavi per entrare nel server non stanno nel backup.

### Scaricare e caricare un backup

Dalla `2.0.0-alfa.26`. Un backup che sta solo sul server, o solo nell'archivio fuori, si perde con loro; e su un
server nuovo senza archivio non c'era modo di portarne uno. Nella pagina Backup:

- **"Scarica un backup"**: chiede quale (`ultimo`, oppure il nome, come lo mostra "Mostra i backup") e lo prepara da
  scaricare, con il suo nome vero (`takit-20261120-034000.tar.gz.gpg`). Lo prende da questo server, da quello caricato
  o dall'archivio fuori dal server. È cifrato: senza la chiave dei backup non si apre. Resta da scaricare un'ora, una
  volta sola. Un backup può essere grande (fino a 20 GB): la console lo dà a pezzi, leggendolo dal disco, e la pagina
  dice a che punto è (`37% di 1,2 GB`). Se il collegamento cade a metà, il file resta sul server e si riprova con lo
  stesso pulsante "Scarica" (finché non scade).
- **"Carica un backup"**: si sceglie il file dal proprio computer; la pagina lo manda e dice a che punto è (c'è
  "Interrompi il caricamento"). Poi il backup sta tra quelli di questo server, pronto per "Ripristina un backup". Il
  nome deve essere quello dato dallo stack: è lì la data del backup. Un nome cambiato dal computer
  (`takit-… (1).tar.gz.gpg`) si rifiuta e il risultato dice di ridargli il suo nome.

Che cosa si controlla al caricamento: il nome, la grandezza e l'impronta (che il file arrivato sia quello mandato),
e **che sia fatto come un backup dello stack**: un file cifrato con una password da `gpg`, con i dati protetti da
modifiche, intero. Il contenuto (dominio, moduli, completezza) non si può guardare senza la chiave: lo controlla
"Ripristina un backup", prima di toccare qualcosa. Un backup che c'è già su questo server non si tiene due volte.

Dove sta: nella sottocartella `caricati` della cartella delle copie, **uno solo** (uno caricato dopo prende il suo
posto). Lì le copie di ogni notte, che delle loro tengono solo le ultime, non lo cancellano. Se un backup con lo
stesso nome c'è sia qui sia caricato sia fuori, vale quello più vicino: su questo server, poi caricato, poi fuori.

## Gli aggiornamenti

**Un pulsante solo: "Aggiorna tutto"** (pagina Sistema, dal 4/12/2026; richiesta: "tutto il sistema degli aggiornamenti
è un po' macchinoso"). Fa, uno alla volta, quello che prima si faceva in tre posti:

1. "Esegui un backup ora", se i backup sono attivi. Se non riesce **si ferma**: niente aggiornamenti senza una copia.
2. "Aggiorna lo stack all'ultima versione". Se la versione nuova cambia come è installato un modulo, la console ne
   rifà da sola l'installazione, e il giro aspetta che abbia finito. Se lo stack avvisa che ripartirà il TAK Server,
   lo preme la seconda volta da solo: la conferma di "Aggiorna tutto" lo dice già.
3. "Controlla gli aggiornamenti", con il controllo di compatibilità delle versioni nuove.
4. "Aggiorna alla versione nuova" per ogni modulo che ne ha una **compatibile**. Le altre non le tocca.
5. "Esegui il collaudo del server".
6. Il riepilogo: una riga per ogni cosa fatta, con ✔ o ✖, e quello che non ha installato con il perché.

Mentre va, il Riepilogo dice a che punto è. Tra le ultime operazioni
restano i passi veri (il backup, lo stack, il collaudo) e, per ultimo, il riepilogo: i passaggi con cui il giro si
rimette in coda non si vedono (2.0.1), a meno che uno vada male.

**Il percorso a tappe** (dalla 2.4.5, 12/12/2026; richiesta: "procedi con l'aggiornamento a tappe"). Fino a
qui il Riepilogo aveva una riga sola tra le cose da fare ("Aggiornamento in corso: sta facendo ..."). Ora, in cima
al Riepilogo e alla pagina Sistema, c'è "Aggiornamento in corso" con le tappe una sotto l'altra: quelle fatte (con
la riga "in breve" del loro risultato), quella che sta lavorando, la prossima, quelle che vengono dopo, e in fondo
il riepilogo. Una tappa non riuscita è rossa e dice perché; il backup saltato perché i backup non sono attivi lo
dice. Sotto lo stack compaiono le installazioni che la console rifà da sola. I moduli da aggiornare si sanno solo
dopo il controllo delle versioni: prima c'è la tappa "Moduli con una versione nuova".

- Le tappe le legge il servizio web a ogni richiesta (`giro_dal_vivo` in `takit_console.py`): i passi già messi in
  coda dal file del giro, com'è andato ognuno dai risultati, chi lavora adesso dal lavoro in corso, quello che viene
  dopo dalla fase. Lo stato scritto da chi lavora resta fermo per tutta la durata di un passo: non basterebbe.
- Alla fine il riepilogo ha la stessa forma: la pagina prende le righe "Che cosa è stato fatto" del risultato e le
  disegna come tappe, in vista e non tra i dettagli. Quello che non è stato installato è una tappa gialla.
- Il tempo che manca non c'è: la console non lo sa, e non lo inventa.
- Durante il giro, nel Riepilogo e in Sistema il riquadro del lavoro in corso non c'è (il percorso dice tutto); nelle
  altre pagine è una riga, "Aggiornamento in corso · le tappe sono nel Riepilogo".
- **Finito il giro**, il suo riepilogo resta in cima al Riepilogo, con le tappe, finché non si preme "Segna come letto" (vale su quel dispositivo) o per una settimana. Se finisce male, il titolo lo dice.
- Subito dopo l'aggiornamento dello stack, se la versione nuova scriverebbe diverso il file dell'ingresso, lo stack
  preme da solo "Aggiorna gli indirizzi dei moduli": l'ingresso riparte, qualche secondo senza pagine. Nel percorso
  compare sotto lo stack.

**Che cosa cambia nella versione nuova** (dalla 2.4.5, 12/12/2026; richiesta: "anche il 'cosa cambia in questa
versione' mi piace"). Nel Riepilogo la riga "Disponibile la versione X dello stack" ha, aperto, l'elenco "Che cosa cambia":
le voci di `docs/novita.md` delle versioni tra quella di questo server e quella nuova, lette dal controllo degli
aggiornamenti dalla versione scaricata (non installata). Ogni voce dice anche se il TAK Server riparte. Sotto c'è l'ora
del controllo: se nel frattempo è uscita un'altra versione si scarica quella, e se fa ripartire il TAK Server il
pulsante lo chiede prima, come sempre. Con lo stesso numero di versione (modifiche al diario o alle prove) lo dice.
Alla fine di "Aggiorna lo stack" il risultato riporta le stesse voci.

**Le novità della versione nuova di un modulo** (dalla 2.12.0, 2/1/2027; richiesta: "sarebbe bello se per ogni
aggiornamento si potesse consultare una scheda novità prima di procedere"). Ogni riga che annuncia la versione nuova di
un modulo, nel Riepilogo e nella pagina del modulo, ha la voce "Novità della X" (o "Novità, dalla A alla B" se in mezzo
ci sono più versioni), chiusa finché non la si apre.

- Per un programma con i rilasci su GitHub è il testo che il suo progetto scrive a ogni rilascio. Il controllo degli
  aggiornamenti lo legge dalla stessa risposta in cui trova la versione (`aggiornamenti.novita_su_github`) e lo riduce
  a punti di testo semplice (`novita.punti_di_un_rilascio`): al massimo dieci per versione, di trecento caratteri, senza
  rimandi, figure, ringraziamenti; le versioni raccontate sono al massimo sei. Sotto c'è il rimando alla pagina del
  rilascio. È testo scritto da altri, nella loro lingua: la pagina lo mostra come testo, e come rimando accetta solo
  una pagina dei rilasci su github.com (`takit_console.novita_di_un_modulo`). Non passa al connettore dell'Assistente.
- Per un programma che non ha i rilasci su GitHub le legge il controllo di compatibilità del modulo, da dove il programma
  le pubblica, e le lascia in `$TAKIT_PROVA/novita.txt`; il motore le annota in `novita-dei-moduli.json`. L'Hub di
  ICARO le prende dalle etichette dell'immagine `api`: `org.opencontainers.image.created` (la data) e
  `org.icaro.novita` (il testo, un punto per riga), se chi pubblica ICARO le scrive.
- Se non ci sono, la voce lo dice: "Le novità di questa versione non sono disponibili".

**Ogni versione nuova nel Riepilogo** (dalla 2.12.0; richiesta: "oggi non vengo avvisato sul riepilogo se c'è qualcosa
di nuovo"). Fino alla 2.11 una versione "da verificare" che il server prova da solo di notte, o ancora "da provare",
si vedeva solo nella pagina del modulo (24/11/2026: "mostrare un avviso solo se c'è un problema"). Per l'Hub di ICARO,
che passa sempre dalla prova su una copia, voleva dire nessun annuncio finché la prova non era passata. Adesso sono
righe del Riepilogo anche queste, "in verifica" e "da controllare": righe normali, non avvisi, con "Apri" e senza
pulsanti che installano o provano. Restano avvisi la versione non compatibile, la prova rimandata da tre notti e il
controllo non riuscito due volte.

Non fa niente di suo: mette in coda gli stessi pulsanti che si premerebbero a mano (`strumenti/aggiorna_tutto.py`), e
tra un passo e l'altro si rimette in coda in fondo. A che punto è sta in `aggiorna-tutto.json`, tra i file di lavoro:
regge anche la ripartenza della console dopo l'aggiornamento dello stack. Ogni passo compare tra le ultime
operazioni; l'ultimo "Aggiorna tutto" è il riepilogo. **Non parte mai da solo.** Il pacchetto del TAK Server resta a
parte (va scaricato da tak.gov). I pulsanti di prima restano, per chi vuole fare un passo solo.

**Da quale versione parte un modulo che si installa per la prima volta** (dal 4/12/2026; richiesta: "le nuove
installazioni devono sempre partire dalle versioni più recenti pubblicate"). Dall'ultima versione pubblicata **rimasta
senza correzioni per tre giorni**, se passa il controllo di compatibilità del modulo; altrimenti da quella di riserva
scritta nella scheda (`versione.provata`), e il risultato dell'installazione dice perché:

- "senza correzioni per tre giorni" vuol dire: pubblicata da almeno tre giorni, e senza che nei tre giorni dopo ne sia
  uscita una più alta (della stessa versione principale, dove la scheda dice quanti numeri la fanno). Non basta
  "pubblicata da tre giorni": TAK Portal tra l'1 e il 3/12/2026 ha pubblicato cinque versioni, ognuna per correggere la
  precedente, e il 4/12 "la più nuova con tre giorni" sarebbe stata la 2.1.0, quella con i difetti;
- se l'ultima è di una versione principale nuova che il controllo leggero non sa giudicare (Authentik), si prova
  anche l'ultima della principale della riserva;
- se GitHub non risponde, o non dice le date, vale la riserva;
- un ripristino tiene le versioni del backup; un modulo già installato non cambia versione da solo;
- con `TAKIT_SENZA_ULTIME=1` nell'ambiente non si chiede niente a nessuno (lo usano le prove).

La versione di riserva della scheda non va più alzata a ogni uscita, e l'elenco `versioni-provate.txt` del portale non
si allunga più a mano: ogni server annota da solo il codice della versione che installa. Le versioni nuove di un modulo
**già installato** vengono proposte appena escono, come prima: i tre giorni valgono solo per la prima installazione.
Dal 4/12/2026 "Controlla gli aggiornamenti" guarda solo i moduli installati: di uno non installato non c'è niente da
aggiornare (prima lo confrontava con la versione della scheda, e ogni uscita sarebbe diventata un avviso per niente).

Ogni giorno, e quando si preme "Controlla gli aggiornamenti" nella pagina Sistema, lo stack guarda se è
uscita una versione nuova di ogni modulo che dice dove guardare (voce `versione` della scheda). **Non installa
mai nulla da solo.** Se trova una versione nuova:

- manda un'email, una volta sola per ogni versione;
- dalla `alfa.37` (23/11/2026) il **controllo di compatibilità con lo stack**: parte da solo subito dopo, non accende
  nulla e dura pochi secondi (vedi "Il controllo di compatibilità", qui sotto). L'email dice già il verdetto. Una
  versione già provata dai manutentori dello stack (la versione provata della scheda è almeno quella) è compatibile senza
  controllo;
- se è **compatibile**, la mostra nel Riepilogo, tra le cose da fare (una riga normale, non un avviso: dalla
  `alfa.39` un avviso vuol dire che qualcosa non va), e in cima alla pagina del modulo: in tutti e due i posti c'è il
  pulsante che la installa, e chiede conferma;
- se **non è compatibile**, nel Riepilogo e nella pagina del modulo compare l'avviso "nuova versione X disponibile,
  ma non compatibile", con il motivo in una riga. Il pulsante che la installa non c'è, e il motore la rifiuta anche
  se lo si chiama a mano. "Ricontrolla" rifà il controllo; se un aggiornamento dello stack cambia i file del modulo,
  il controllo si rifà da solo;
- se il controllo leggero **non basta a dirlo** (una versione principale nuova di Authentik o di Node-RED), dalla
  `alfa.38` il server la **prova da solo su una copia**, di notte e solo se è libero (vedi "La prova su una copia",
  qui sotto). La pagina del modulo dice quante notti è stata rimandata e perché; nel Riepilogo compare, come avviso,
  solo dopo tre notti rimandate. Non si installa finché la prova non è passata. "Prova su una copia" nella pagina del
  modulo la fa subito;
- se il controllo **non si è potuto fare** (GitHub non risponde, l'immagine non è ancora pubblicata), la versione
  resta "da controllare", solo nella pagina del modulo: si riprova la notte dopo, o subito con "Controlla adesso".
  Se non riesce due volte di fila diventa un avviso nel Riepilogo;
- se l'aggiornamento non riesce, rimette la versione di prima e lo dice.

**Il controllo di compatibilità.** Non accende nulla e non usa la memoria del server:

- **Ingresso (Caddy)**: la versione nuova legge il file dell'ingresso scritto dallo stack e dice se lo capisce
  (`caddy validate`, senza rete). Scarica l'immagine (circa 50 MB) e dura pochi secondi.
- **Portale (TAK Portal)**: dal progetto ufficiale legge solo due file della versione nuova, quello che dice come si
  accende (`docker-compose.yml`) e quello con il numero di versione (`package.json`): circa 300 KB, un secondo. Se si
  accende in un modo che lo stack conosce è compatibile, e il codice di quella versione si annota: se poi qualcuno
  sposta quel nome su un altro codice, l'aggiornamento se ne accorge e si ferma.
- **Login (Authentik)**: le regole di Authentik. Le correzioni della versione principale in uso (2026.8.6, 2026.8.7…),
  o di una che i manutentori dello stack hanno già verificato, sono compatibili: contengono solo riparazioni. Saltare una
  versione principale non è compatibile (si sale una alla volta). Una versione principale nuova (2026.11) si prova su
  una copia. Quali principali sono uscite lo dice l'elenco dei rilasci su GitHub.
- **Flussi (Node-RED)**: l'immagine che lo stack userebbe è pubblicata (se ne legge solo la descrizione); dentro la
  stessa versione principale (5.x) è compatibile; una principale nuova (6.0) si prova su una copia.
- **Rete radio (mesh2tak)**: dalla release scarica solo `rete-meshtastic.sh` e `SHA256SUMS` (meno di un MB) e non
  lancia nulla: il file è quello della release, dentro c'è scritta quella versione, sa ancora fare quello che lo stack
  gli chiede (le opzioni del comando `installa`). Se è compatibile ne annota l'impronta: l'aggiornamento pretenderà
  lo stesso file.

**La prova su una copia** (Login e Node-RED). Accende la versione nuova con una copia dei dati del modulo (il
database del login, la cartella dei flussi), con un nome di progetto suo (`takit-prova-<modulo>`), senza porte sul
server e senza internet. Al login fa le domande dello stack: parte, applica i file dello stack, la chiave della
gestione è ancora di un amministratore, nelle impostazioni c'è l'indirizzo pubblico, l'elenco LDAP risponde
all'utente di servizio come al TAK Server (fino a 45 minuti, circa 1,6 GB). A Node-RED chiede di caricare tutti i
nodi e far partire i flussi (qualche minuto, circa 600 MB). Alla fine toglie contenitori, reti, volumi e la cartella
della copia, comunque sia andata.

Dalla `alfa.38` (23/11/2026: "Il server deve essere autonomo") il giro di notte la fa **da solo** per le
versioni "da verificare", ma solo con il server libero: memoria libera **senza contare quella di scambio** almeno
quella che serve più 1 GB, carico basso (sotto 0,7 per processore negli ultimi 5 minuti), 2 GB liberi sul disco.
Altrimenti la rimanda alla notte dopo; dopo 14 notti rimandate manda un'email. A mano ("Prova su una copia") conta
anche la memoria di scambio.

Una notte rimandata **non è un risultato** (dalla `alfa.40`): il motore esce con il codice 75, la console non ne tiene
un'operazione e non scrive per posta. Vale anche per il controllo leggero che di notte ancora non riesce e per la prova
su una copia che parte ma non arriva in fondo (le immagini non si scaricano). Il motore conta e scrive una volta sola:
alla quattordicesima notte per la prova su una copia, al terzo tentativo di fila per il controllo leggero. Il verdetto,
quando arriva, lo scrive il motore e la console non lo ripete. Fino alla `alfa.39` ogni notte rimandata lasciava
un'operazione nella console e mandava un'email "giro di notte: da guardare".

**Una versione principale alla volta** (dalla `alfa.40`, schede formato 14, `versione.novita.passo`). Authentik si
aggiorna una principale alla volta (2026.8 → 2026.11 → 2027.2). Il controllo degli aggiornamenti proponeva sempre la
versione più alta: con due principali uscite proponeva la seconda, che il controllo di compatibilità rifiuta ("si
salta la 2026.11"), e la prima non la proponeva mai. Ora, per il login, propone l'ultima correzione della principale
subito dopo quella in uso; installata quella, la successiva.

**Se GitHub non risponde** il controllo tiene la versione nuova trovata l'ultima volta (dalla `alfa.40`): prima
spariva dalla console con il suo pulsante e, tornato GitHub, veniva annunciata per posta una seconda volta.

Il controllo non trova un difetto interno di una versione nuova: quello si vede solo installandola. E non sa
adattare lo stack a cambiamenti che nessuno ha previsto (un programma in più, un database di un'altra versione
principale): allora dice "non compatibile", il server resta sulla versione che funziona, e serve un aggiornamento
dello stack.

Il TAK Server non si può controllare da soli: tak.gov non dice in modo automatico quale sia l'ultima versione.
Lì l'aggiornamento resta legato al file che l'amministratore carica (vedi "Il TAK Server: passare a un pacchetto
nuovo", qui sotto).

Moduli con la versione controllata: Login (Authentik), TAK Portal e, dal `2.0.0-alfa.19`, l'Ingresso (Caddy,
dalle uscite di `caddyserver/caddy` su GitHub). Prima l'ingresso usava l'immagine `caddy:2`, cioè "l'ultima
uscita il giorno in cui si scarica": un server reinstallato o un'immagine scaricata di nuovo poteva passare a
una versione nuova senza che nessuno l'avesse scelta. Ora la versione è scritta e cambia solo con "Aggiorna".
Dal `2.0.0-alfa.20` anche la rete radio (uscite di mesh2tak) e dal `2.0.0-alfa.22` Node-RED (uscite di `node-red/node-red`).

**Quale versione è "la nuova".** Dal `2.0.0-alfa.22` lo stack guarda gli ultimi 30 rilasci del progetto su GitHub
e prende quello con il numero più alto, saltando bozze e prove (alpha, beta, rc). Prima prendeva quello che
GitHub chiama "l'ultimo", cioè il rilascio fatto per ultimo: un progetto che ripara anche una serie vecchia
(Node-RED fa uscire la 4.1 accanto alla 5.0, Authentik corregge le versioni di prima) lo faceva sembrare più
vecchio di quello installato, e la versione nuova non si vedeva. Può essere il motivo per cui il 19/11 il
controllo sul laboratorio non ha proposto Authentik 2026.8.5: da vedere al prossimo controllo.

**Quale versione ha un server.** Ogni server annota la versione di ogni modulo che installa
(`<lavoro>/versioni.json`): quella provata con lo stack al momento dell'installazione, poi quella scelta con
"Aggiorna". La versione provata scritta nella scheda è **quella da cui parte un server nuovo**, e segue
l'ultima uscita (decisione del 19/11: "per una nuova installazione usa le versioni più recenti dei
componenti"): cambiarla non cambia niente su un server già installato, che riceve la versione nuova come
proposta, tra le cose da fare. Un server installato prima del 19/11 non aveva niente di annotato: lo fa il
primo `aggiorna.sh` (`motore.py sistema`), con le versioni che lo stack installava allora
(`aggiornamenti.PROVATE_PRIMA`).

Lo stesso controllo conta anche le modifiche dello **stack** uscite dopo la versione del server, e il Riepilogo
mostra "Nuova versione dello stack disponibile". Quel conto è scritto insieme alla versione per cui vale
(`aggiornamenti.json`, voce `stack.versione`): appena lo stack viene aggiornato l'avviso sparisce, e non dice
più niente fino al controllo successivo (dal `2.0.0-alfa.12`; prima restava fino al controllo del giorno dopo,
anche a stack aggiornato).

**Moduli da reinstallare dopo un aggiornamento dello stack** (dalla `alfa.29`). Un aggiornamento dello stack può
cambiare i file con cui si installa un modulo (la sua cartella `servizi/`: che cosa si accende e come si prepara).
Finché non si preme "Aggiorna l'installazione" il modulo gira come prima, senza le novità: il 20/11 la porta 9001 del
TAK Server non rispondeva per questo. "Aggiorna lo stack" lo diceva solo nel suo risultato, che si legge una volta.
Adesso ogni installazione riuscita fino in fondo (anche un aggiornamento di versione) annota in `installati.json` le
impronte (sha256) dei file di `servizi/` del modulo; la console le confronta con i file di adesso e, se sono diversi,
mette in **"Da fare"** e in cima alla pagina del modulo "Aggiornamento dell'installazione necessario", con il pulsante (chiede
conferma: per il TAK Server dice dei telefoni che si scollegano). La riga sparisce quando l'installazione è riuscita.
Un modulo spento non la mostra: "Riaccendi" rifà già l'installazione. Per i moduli installati prima della `alfa.29`
le impronte di allora le ricostruisce, una volta, il primo `aggiorna.sh` (`motore.py sistema`): il commit su cui era
lo stack all'ora dell'ultima installazione (o dell'ultimo aggiornamento di versione riuscito) si legge nel registro dei
movimenti di git (reflog), i file da git. Se git non lo sa dire, per quel modulo non si dice niente finché non viene
reinstallato. I file del modulo fuori da `servizi/` (scheda, pulsanti in `azioni/`) si leggono dal disco ogni volta e
non contano.

### Il TAK Server: passare a un pacchetto nuovo

Dalla `alfa.27`. Si scarica da tak.gov il pacchetto nuovo (`takserver-docker-hardened-…zip`) e lo si carica nel
riquadro "Pacchetto di TAK Server" della sua pagina. Caricarlo non cambia niente: il TAK Server resta con il pacchetto
in uso, anche con "Aggiorna l'installazione", che lo dice. Poi, tra le azioni delicate, **"Aggiorna il TAK Server al
pacchetto caricato"**: da mezz'ora a un'ora, con il TAK Server fermo solo per lo scambio, di solito pochi minuti. Lo fa
`moduli/nucleo-tak/azioni/pacchetto.py`, nell'ordine:

1. **I controlli, senza toccare niente.** Il TAK Server è acceso e risponde con la sua versione: glielo si chiede con
   il certificato dei moduli, come dopo, per sapere se la versione nuova va. La versione del pacchetto caricato,
   letta dentro il pacchetto (`tak/version.txt`): più vecchia, rifiutata (un database aggiornato non torna indietro);
   uguale, si rifanno le immagini. Il pacchetto è quello "hardened" per Docker. C'è spazio per il pacchetto aperto, le
   immagini nuove e una copia del database. Nessun backup o ripristino in corso.
2. **Un backup dello stack**, se i backup sono impostati.
3. **La preparazione, mentre il TAK Server lavora.** Il pacchetto nuovo si apre accanto a quello in uso
   (`pacchetto-nuovo`) e riceve quello che è di questo server: `CoreConfig.xml`, `UserAuthenticationFile.xml`,
   `certs/files`, le regole su quanto tenere i dati (`conf/retention/*.yml`: le imposta "Imposta la conservazione dei
   dati"), le missioni archiviate (`mission-archive`) e le cartelle create dal TAK Server che il pacchetto nuovo non ha. Non i registri, che restano con il pacchetto di
   prima, e non `TAKIgniteConfig.xml`, che la versione nuova rifà dal suo esempio. La configurazione si scrive come
   all'installazione; le due immagini si costruiscono da capo (`--pull --no-cache`, etichetta il nome del pacchetto).
   Poi si guarda che il database nuovo usi la stessa versione principale di PostgreSQL dei dati: se no, ci si ferma.
4. **Lo scambio, a TAK Server fermo** (avvisi email in pausa, nessun backup insieme): si copiano i dati del
   database, si riportano configurazione, utenti e certificati di quel momento, la cartella in uso va nella copia del
   tentativo (`tentativo/pacchetto`, con il database in `tentativo/database`) e quella nuova al suo posto.
5. **L'accensione**, con il motore, come "Aggiorna l'installazione". Partendo, il database del TAK Server aggiorna da
   solo il suo schema. Si aspetta fino a 25 minuti che il TAK Server risponda **con la versione nuova** e che la porta
   8089 accetti collegamenti; se il suo contenitore si ferma, non si aspetta oltre.
6. **Se non risponde come deve, si torna da soli** a com'era: database copiato al passo 4, cartella e immagini di
   prima, e si controlla che risponda la versione di prima. La cartella del tentativo resta in `pacchetto-tolto`, con
   i suoi registri, per il rapporto dell'assistenza.

**Il punto di ritorno è sempre una versione che funzionava** (dalla `alfa.28`; nella `alfa.27` ogni tentativo
sostituiva il punto di ritorno anche se poi non riusciva; 20/11: "deve ritornare indietro ad una versione
stabile e funzionante"). La copia fatta al passo 4 sta a parte, in `<dati>/nucleo-tak/tentativo/`, e diventa il punto
di ritorno (`<dati>/nucleo-tak/prima/`) **solo quando la versione nuova risponde**. Un tentativo che non riesce, o che
si interrompe, viene tolto e lascia il punto di ritorno com'era: il risultato lo dice ("Il punto di ritorno non è
cambiato: è ancora la ..."). **"Torna al pacchetto di prima"** rimette la versione del punto di ritorno con il
database di quel momento: quello che è arrivato dopo si perde, ma prima finisce in un backup. Il punto di ritorno
cambia solo con il prossimo aggiornamento riuscito; lo spazio che occupa non conta tra quello che serve per
aggiornare (se non basta, il disco va ingrandito: il punto di ritorno non si toglie per far posto). Certificati e utenti restano quelli di adesso; la configurazione torna quella di prima, perché quella
scritta dalla versione nuova potrebbe avere voci che la vecchia non conosce, e allora non partirebbe.

Con lo stesso pacchetto in uso il pulsante **rifà le immagini da capo**, con gli aggiornamenti di sicurezza usciti per
il loro sistema operativo (etichetta `<pacchetto>-rAAAAMMGGhhmmss`, scritta in `.etichetta` nella cartella del
pacchetto). In laboratorio è il modo di provare tutto il giro senza un pacchetto nuovo.

Il **tempo**: i due pulsanti hanno 90 e 60 minuti. Se a immagini pronte non resta il tempo per accendere e, se serve,
tornare indietro, il TAK Server non si ferma; una costruzione che ci mette troppo si interrompe. Un lavoro interrotto
comunque (server spento) lascia un diario (`<dati>/nucleo-tak/aggiornamento.json`): lo sistema il pulsante premuto
dopo, uno dei due. Se la versione nuova era partita e risponde, l'aggiornamento si chiude come riuscito; altrimenti
si rimette com'era. Con il diario e la cartella in uso fuori posto, "Aggiorna l'installazione" non apre il pacchetto
da capo (farebbe certificati nuovi).

Quando una costruzione si ferma su uno dei due guai noti delle immagini del TAK Server (un `curl` che vuole un OpenSSL
più nuovo; gli archivi di PostgreSQL che non hanno ancora la versione minore di RHEL più recente), il file di
costruzione si corregge e si riprova una volta, anche alla prima installazione. I rimedi vengono da infra-TAK (vedi
`provenienza.md`); i file del pacchetto si toccano solo se serve.

Non previsto: un pacchetto con un'altra versione principale di PostgreSQL (serve un'esportazione e un'importazione
del database, come infra-TAK fa per il passaggio alla 5.8) e il passaggio da un TAK Server installato come pacchetto
di sistema (il server takit di oggi): sono il trasloco, da fare a parte.

## Caricare un file dalla console

Un modulo può aspettare un file che solo l'amministratore può procurarsi (voce `pacchetto` della scheda). Il
caso che conta è il TAK Server: il suo pacchetto si scarica da tak.gov con il proprio account. Nella pagina del
modulo c'è "Scegli il file da caricare", con la barra che dice a che punto è.

- Il file lo riceve il servizio web, in una cartella sua, e ne calcola l'impronta. Non lo apre.
- Chi lavora lo copia in una cartella dove scrive solo l'amministratore e ricontrolla tutto sulla copia:
  impronta, grandezza, che sia davvero uno zip, che dentro non ci siano percorsi che escono dalla loro cartella,
  che contenga quello che la scheda si aspetta. Solo allora lo tiene, tra i dati del modulo.
- Non viene aperto né lanciato nulla al momento del caricamento. Il file resta sul server: non va in chat né nel
  repository.
- Nel risultato c'è l'impronta sha256, da confrontare con quella pubblicata dove lo si è scaricato.
- Un modulo che aspetta un file non si installa finché il file non è caricato.
- Mentre si carica, gli altri pulsanti aspettano e c'è "Interrompi il caricamento". Se nel frattempo è partito un
  lavoro dello stack (il giro di notte, un rimedio della sorveglianza), dalla `alfa.26` il controllo del file parte
  dopo: prima il file si buttava e andava caricato di nuovo.

## L'accesso diretto

Il primo giorno ingresso e login non ci sono ancora: sono moduli che si installano dalla console. Per questo
la console ha un accesso diretto, con una password, su una porta sua (19392) e con un certificato provvisorio
(il browser avvisa: è previsto).

- Si apre con il comando di installazione (`installa.sh`), che al primo lancio chiede di **scegliere la
  password**, scrivendola due volte nel terminale. Non viene mai mostrata e sul server resta solo la sua
  impronta. Deve avere almeno 12 caratteri e non essere ovvia: una password scelta da una persona è più
  debole di una casuale, quindi qui si chiede il minimo che la protegge da chi prova a indovinarla.
- Per cambiarla o riaprire l'accesso: `takit_console.py apri-accesso`, sempre dal terminale del server.
- **Non si chiude da solo.** Resta aperto, anche dopo che ingresso e login sono installati, finché
  l'amministratore non lo chiude dal Riepilogo. Finché è aperto, il Riepilogo lo ricorda.
- **Si chiude solo entrando dal login.** Chi è entrato con la password non può chiuderlo: così chi lo chiude ha
  appena dimostrato che il login funziona, e non resta fuori.
- Chiuso l'accesso, la porta smette di ascoltare e chi era dentro con la password viene buttato fuori. Per
  riaprirlo serve di nuovo il comando sul server, che cambia la password.
- **Chi è entrato con la password deve rientrare ogni volta che la console riparte** (dopo "Aggiorna lo
  stack", dopo un riavvio del server): quel login sta nella memoria della console. La pagina se ne accorge,
  torna da sola alla porta, che spiega perché, e dopo la password ritrova l'operazione che si stava
  aspettando. Dal login questo non succede.
- Dopo cinque password sbagliate dallo stesso indirizzo, quell'indirizzo si ferma per cinque minuti; gli altri
  possono entrare (dalla 2.8.2: prima si fermavano tutti). Su quella porta conta solo la password: quello
  che il browser dice di essere non viene letto.

Finché resta aperto, sulla rete c'è una console con i poteri di amministratore protetta solo da quella
password. È buona regola chiuderlo quando non serve, o limitare quella porta al proprio indirizzo dal firewall
di Hetzner.

## Come è fatta

Due programmi, nello stesso file `console/takit_console.py`:

| Comando | Chi è | Che cosa fa |
|---|---|---|
| `servi` | il servizio web, senza privilegi | Mostra la pagina e mette le richieste in una cartella. Non lancia nulla |
| `lavora` | chi esegue, come amministratore | Svuota la cartella, ricontrolla tutto, lancia il file del pulsante |

La pagina non manda mai comandi: manda il nome di un modulo e il nome di un pulsante. Che cosa lanciare lo
decide la scheda, riletta ogni volta da chi lavora.

**Come si difende la pagina** (dal `2.0.0-alfa.19`). Ogni risposta del servizio web dice al browser:

| Regola | Che cosa impedisce |
|---|---|
| `Content-Security-Policy`: la pagina parla solo con la console (`connect-src 'self'`), non carica niente da fuori, niente plugin (`object-src 'none'`) | che un testo finito nella pagina (il nome di un utente, una riga di un registro) diventi un programma che manda i dati altrove |
| `frame-ancestors 'none'` e `X-Frame-Options: DENY` | che un altro sito metta la console dentro la sua pagina e faccia premere un pulsante all'amministratore senza che se ne accorga |
| `Referrer-Policy: no-referrer` | che l'indirizzo della console arrivi ai siti che si aprono dai suoi collegamenti |
| `X-Content-Type-Options: nosniff`, `Cache-Control: no-store` | che un file scaricato venga aperto come pagina, che le pagine restino nella cache del browser |
| `Strict-Transport-Security` (un anno, solo questo indirizzo) | che il browser, dopo la prima volta, entri senza il lucchetto |
| `Permissions-Policy` | fotocamera, microfono, posizione, pagamenti: la console non li chiede e non può chiederli |

Restano permessi il programma e lo stile scritti dentro la pagina (`'unsafe-inline'`): la pagina è un file
solo, ed è quello che la tiene semplice da controllare. Per questo ogni testo che arriva dal server entra nella
pagina come testo (`textContent`), mai come pezzo di HTML: le prove lo controllano.

## Il file dell'impianto

Dice alla console che cosa gira su questo server. Esempio in `console/impianto-esempio.json`.

| Voce | Cosa contiene |
|---|---|
| `formato` | `1` |
| `profilo` | Il profilo di questo server, per esempio `centrale` |
| `dominio` | Facoltativa. Il dominio, per esempio `esempio.org`: serve a comporre gli indirizzi delle pagine |
| `estensioni` | Facoltativa. Le cartelle delle estensioni da caricare, scritte per intero |
| `radice` | Facoltativa. Dove sta questo repository. Se manca, è quello da cui gira la console |
| `lavoro` | Facoltativa. Dove la console tiene coda e risultati |
| `porta` | Facoltativa. La porta su cui ascolta il servizio web, solo su 127.0.0.1 |
| `posta`, `copie`, `campanello`, `icaro` | Facoltative. Le scrivono i pulsanti della console (pagine Posta di servizio, Backup, Sorveglianza, ICARO) |
| `federazione` | Facoltativa. La scrive la pagina Federazione: `accesa` (vero o falso) e `server`, l'elenco dei server federati con nome, autorità (impronta e nome), canali, direzione e, se è questo server a collegarsi, `collegamento` (indirizzo e porta). Quello che il TAK Server fa davvero sta nella sua configurazione |
| `nomi` | Facoltativa (dalla `alfa.28`). La scrive "Cambia il nome di una pagina" (Ingresso): per ogni pagina rinominata (`sistema/admin`, `portale/takportal`, `flussi/flussi`) il nome scelto, la parte prima del dominio. Vedi "Gli indirizzi dei moduli" |

Nel file non ci sono segreti.

## Gli indirizzi dei moduli

Dalla `alfa.28` (20/11: "caddy dovrebbe mostrare tutti gli indirizzi degli altri moduli, eventualmente
modificabili"). Nella pagina **Ingresso (Caddy)** il riquadro "Indirizzi dei moduli" elenca, per i moduli in uso:

- le **pagine**, un nome per riga, con il modulo e chi entra (aperto a tutti, con il login, solo amministratori, con
  il certificato). Il nome si apre con un tocco; in cima c'è il nome del server da solo, che risponde soltanto
  "ingresso acceso" e serve a vedere che nome e certificato funzionano. `takserver.<dominio>` ha una pagina solo per
  ottenere il certificato pubblico: i dispositivi entrano dalle porte dirette;
- le **porte dirette**, che portano ai moduli senza passare dall'ingresso (80 e 443 dell'ingresso, 8089, 8443, 8446 e
  9001 del TAK Server, ...).

**Il nome si cambia solo a tre pagine**: la console (`admin`), il portale (`takportal`) e l'editor di Node-RED
(`flussi`). Il loro nome lo usa soltanto chi le apre dal browser. Gli altri restano fissi, e la tendina "info" dice
perché:

| Pagina | Perché resta |
|---|---|
| `authentik` (login) | La conoscono ICARO, il portale e ogni pagina dietro al login: cambiarlo vuol dire rifare il collegamento con ICARO insieme a chi gestisce l'Hub |
| `takserver` | È scritto nei certificati del TAK Server e nella configurazione di ogni dispositivo arruolato: andrebbero riarruolati tutti |
| `meshtastic`, `meshtastic-*` | Li gestisce mesh2tak, che si installa e si aggiorna per conto suo |

**Come si cambia** ("Cambia" sulla riga della pagina; lo fa `moduli/ingresso/azioni/indirizzi.py`, pulsante
"Cambia il nome di una pagina" dell'ingresso):

1. **Prima va creato il nome nel DNS**, verso questo server, come gli altri (un record A, o un CNAME verso il nome di
   adesso). Il pulsante controlla che il nome sia scritto bene (2-40 caratteri tra lettere minuscole, cifre e
   trattini), che non sia già di un'altra pagina, anche di un modulo non installato, e che nel DNS porti a questo
   server: se no si ferma e dice che cosa manca, senza toccare niente.
2. **Lo prova**: l'ingresso risponde anche al nome nuovo, con una riga e basta, e ne chiede il certificato. Il pulsante
   aspetta fino a tre minuti che quel nome risponda con un certificato valido (lo chiede all'ingresso di questo server,
   sulla porta 443, con il nome nuovo). Se non succede, l'ingresso torna com'era e non cambia nulla.
3. **Cambia**: il nome va nell'impianto (voce `nomi`), il motore riscrive ingresso e login. La pagina risponde al nome
   nuovo; il **nome di fabbrica resta e porta a quello nuovo** (segnalibri, collegamenti già mandati per email), con
   il resto dell'indirizzo. Nel login è la stessa applicazione, con l'indirizzo nuovo. Se l'ingresso non riparte, si
   rimette il nome di prima.
4. Per il portale **rifà le sue impostazioni** (`TAK_PORTAL_PUBLIC_URL`: il suo indirizzo finisce nelle email che
   manda). Se non riesce lo dice: basta "Aggiorna l'installazione" del portale.
5. Guarda che il nome nuovo risponda e che quello di fabbrica porti lì.

L'ingresso riparte due volte: qualche secondo senza pagine. Per tornare al nome di fabbrica si scrive quello (senza
prova: ha già il suo certificato). Il nome scelto prima di quello nuovo, se non era quello di fabbrica, smette di
rispondere: il risultato lo dice, e il suo record nel DNS si può togliere. Cambiando il nome della console, la pagina
aperta perde la console a metà lavoro: compare il collegamento al nome nuovo, e il login può chiedere di entrare di
nuovo. Le email dello stack scrivono l'indirizzo della console con il nome scelto; i file dei moduli rinominabili
ricevono il nome intero della loro pagina in `TAKIT_PAGINA`. Un backup rimesso su un server nuovo non riporta i nomi scelti
(un nome che lì non porta lascerebbe la pagina senza certificato): le pagine tornano con il nome di fabbrica, il
risultato dice quali nomi c'erano, e si rifanno con "Cambia".

## Che cosa può fare un pulsante, e che cosa no

Un pulsante gira come amministratore del server. Per questo le regole sono strette, e sono controllate due
volte: quando si controllano le schede e di nuovo un attimo prima di lanciare.

- È un file `.sh` che sta dentro la cartella del suo modulo. Niente collegamenti verso altri posti.
- Riceve solo gli argomenti fissi scritti nella scheda. Dalla pagina non arriva nessun testo libero, con una
  sola eccezione dichiarata nella scheda: i campi della voce `chiede` (vedi sotto).
- Il file e le sue cartelle non devono poter essere cambiati da altri utenti del server.
- Dell'ambiente di chi lavora non passa nulla: il file riceve solo le variabili `TAKIT_...` (dove sta lo stack,
  quale profilo, quale modulo, chi ha premuto il pulsante).
- Un pulsante alla volta. Dopo 15 minuti viene fermato.
- Se nel testo che stampa compare il valore di un segreto del server, nella pagina viene sostituito con `•••`.
- Se le schede hanno un errore, la console si ferma del tutto e lo dice: non lancia nulla finché non è sistemato.
- Un modulo che non fa parte del profilo del server non si può lanciare.

### Il login davanti alle pagine

Una pagina che nella scheda ha l'accesso `login` o `login-amministratori` passa dal login. Servono due cose che
dicano la stessa cosa, e il motore le scrive tutte e due dalle stesse schede:

- il file dell'ingresso (Caddy), che prima di lasciar passare chiede al login se chi arriva è entrato;
- il file per il login (Authentik), `<motore>/login/takit-pagine-protette.yaml`: per ogni pagina un fornitore,
  un'applicazione e, per le pagine `login-amministratori`, il legame con il gruppo degli amministratori di
  Authentik (`authentik Admins`). In fondo c'è l'elenco per l'avamposto incorporato di Authentik, che è quello
  a cui l'ingresso fa la domanda, e l'indirizzo del login.

Authentik legge quella cartella da solo (è montata dentro i suoi contenitori) e applica il file all'avvio e a
ogni modifica. Non c'è niente da impostare a mano nella sua pagina di amministrazione.

Da sapere: l'elenco delle pagine dell'avamposto incorporato lo decide lo stack. Una pagina aggiunta a mano a
quell'avamposto dentro Authentik viene tolta alla preparazione successiva.

### Moduli che fanno domande prima di installarsi

Un modulo può dichiarare nella scheda delle domande (`servizi.chiede`). Il primo è il TAK Server, che chiede i
dati dell'autorità di certificazione radice e dell'intermedia.

- Premendo "Installa" la console apre le domande sotto il pulsante. Si installa solo dopo aver risposto a tutte.
- Le risposte sono controllate nella pagina, dal servizio web e da chi lavora. Restano scritte in
  `<lavoro>/risposte.json` e compaiono nella scheda del modulo: non sono segreti.
- Dopo si possono cambiare ("Modifica i dati dell'installazione"). Cambiarle le salva e basta: quello che
  il modulo ha già creato non cambia da solo. Per il TAK Server c'è il pulsante "Rigenera autorità e certificati".
- Un modulo installato prima che le domande esistessero mostra un avviso e chiede di scriverle.

### La posta: impostarla e che cosa manda

Pagina "Posta di servizio" (dal 19/11, console `2.0.0-alfa.8`).

**"Configura la posta"** chiede sei cose: il server del fornitore e la porta, il nome utente e la chiave che il
fornitore dà per mandare la posta, l'indirizzo che manda, chi riceve gli avvisi. Con la porta 465 la cifratura
parte subito, con le altre dopo il saluto (STARTTLS): senza cifratura verso fuori non si manda.
Prima di salvare manda un'email di prova con i dati nuovi: **se non parte non cambia niente**, e una posta che
funzionava resta com'era. Se parte, scrive la voce `posta` nel file dell'impianto (lasciandogli proprietario e
permessi: lo legge anche il servizio web) e nome utente e chiave tra i segreti (`POSTA_UTENTE`,
`POSTA_PASSWORD`). La chiave non compare nel risultato.

"Consegnata" vuol dire accettata dal fornitore, non arrivata: un fornitore può accettare un'email e poi non
recapitarla se l'indirizzo mittente non è tra quelli che ha verificato. Il risultato lo ricorda.

**"Invia un'email di prova"** la manda con le impostazioni di adesso e le mostra (senza i segreti).

**Che cosa arriva per posta**, una volta impostata:

| Quando | Chi la manda |
|---|---|
| Un modulo smette di rispondere (dopo due giri di sorveglianza non riusciti) o torna a funzionare | la sorveglianza |
| Lo stack ha premuto da solo un rimedio: quale, perché, com'è andata, con le righe "In breve" | chi lavora per la console, appena il rimedio finisce |
| Un rimedio premuto tre volte in un giorno non è bastato: lo stack si ferma e serve una persona | la guardia, una volta al giorno per modulo |
| Un pulsante delle operazioni notturne ha qualcosa da segnalare: un certificato che sta per scadere (a 90, 75, 60, 45 giorni, poi ogni giorno sotto i 30), il certificato pubblico rinnovato con il TAK Server riavviato, un errore | chi lavora per la console |
| Un backup è da verificare | i backup |
| Sono usciti aggiornamenti | il controllo di ogni mattina |
| Un gateway della rete radio non risponde, perde la radio o il TAK Server, il suo certificato scade, un ripetitore tace (dal `2.0.0-alfa.20`) | la rete radio (mesh2tak), con `posta.py manda`: rispetta la pausa degli avvisi |

Una notte in cui i pulsanti non hanno niente da dire non manda niente. Quello che preme una persona non manda
niente: il risultato ce l'ha davanti. Se la posta non parte, chi lavora va avanti lo stesso; com'è andato
l'ultimo invio lo dice il controllo del modulo ("ultima email non consegnata: ...").

### La rete radio (mesh2tak)

Dal `2.0.0-alfa.20` (con mesh2tak 1.21.0) la pagina della rete Meshtastic si installa dentro lo stack, come modulo
aggiuntivo **Rete radio (mesh2tak)**. mesh2tak resta nel suo repository pubblico: il modulo scarica dalla sua
release su GitHub `rete-meshtastic.sh`, lo controlla e lo lancia con `installa --takit-stack`. Controlli prima di
lanciarlo da amministratore: l'impronta deve essere quella del `SHA256SUMS` della release; per le versioni provate
con lo stack, quella scritta in `moduli/rete-radio/servizi/versioni-provate.txt`; dentro deve esserci scritta proprio
quella versione. È il primo modulo con i servizi del server invece che di Docker (formato 8 delle schede).

| Che cosa | Chi lo fa |
|---|---|
| L'indirizzo `https://meshtastic.<dominio>` e il suo certificato | l'ingresso dello stack, dalla scheda |
| Il login davanti alla pagina: solo gli amministratori | il login dello stack, dalla scheda (aperti a tutti solo `/accesso/*`, le registrazioni dei Raspberry, e l'icona) |
| Un indirizzo per gateway, `https://meshtastic-NOME.<dominio>` ("Gestisci la radio"), dal `2.0.0-alfa.21` con mesh2tak 1.22.0 | mesh2tak scrive l'elenco dei gateway in `<dati>/rete-radio/pagine.json` e chiede alla console "Aggiorna gli indirizzi dei moduli" (pagina Sistema); l'ingresso pubblica ogni indirizzo dietro al login, solo amministratori, verso il tunnel del gateway: passa solo il nome di chi è entrato, niente cookie. Qualche secondo senza pagine, mentre l'ingresso riparte |
| La pagina, le registrazioni dei Raspberry, le domande ai gateway attraverso i loro tunnel | il servizio della pagina di mesh2tak (solo su `127.0.0.1:19400`, senza privilegi) |
| I tunnel dei gateway: porta 22, un utente `ponte-NOME` per gateway che può solo tenere aperta la sua porta | sshd del server, con le regole di mesh2tak |
| Gli avvisi per email | la posta di servizio dello stack: li manda root con `posta.py manda`, e la pausa degli avvisi della Sorveglianza vale anche per loro |
| L'aggiornamento del server | la console: pagina Rete radio, "Aggiorna alla X", come gli altri moduli. Dalla 1.22.0 anche dalla pagina della rete, "Aggiorna il server": mesh2tak chiede alla console di controllare gli aggiornamenti e poi di installare la versione nuova, con il nome di chi l'ha premuto |
| Le figure delle icone sulla mappa | il catalogo delle icone di ATAK di infra-TAK (`nodered/icon-catalog.json`), che il modulo scarica da un commit fisso e usa solo con l'impronta scritta in `servizi/catalogo-icone.txt`. Se non arriva, la pagina mostra i nomi delle icone |
| L'aggiornamento dei gateway | la pagina della rete, come prima |
| I backup | i backup dello stack: `/etc/mesh2tak-rete` e i dati del servizio della pagina (rilievo e luoghi no: si riscaricano) |

Dal `2.0.0-alfa.21` con mesh2tak 1.22.0 la pagina fa tutto quello che fa accanto a infra-TAK, compresi "Gestisci
la radio" da internet, "Aggiorna il server" e le figure delle icone. Con mesh2tak 1.21.0, o con uno stack più
vecchio, "Gestisci la radio" si fa dalla rete di casa del gateway e le icone si scelgono per nome. Resta una
differenza voluta: per i gateway nuovi il certificato è il `.p12` di "Crea il certificato per un programma" (pagina
TAK Server), con la sua password; l'indirizzo del TAK Server la pagina lo propone già (`takserver.<dominio>`).

**Disinstallare** toglie utenti, regole di sshd, servizi e file di mesh2tak, dopo averne messo da parte una copia in
`<dati>/rete-radio/tolta/` (se la copia non riesce non toglie niente). I gateway restano accesi e portano le radio al
TAK Server; per tornare sulla pagina, dopo una nuova installazione, vanno approvati di nuovo.

**Il server takit in funzione** (accanto a infra-TAK) si aggiorna dalla pagina della rete come sempre: ogni release
di mesh2tak va provata sia accanto a infra-TAK sia nello stack prima di uscire.

### Il certificato per un programma

Dal `2.0.0-alfa.17`, pagina del TAK Server, "Crea il certificato per un programma": per collegare un sensore,
un ponte verso un altro sistema, uno strumento di prova. Chiede il nome del programma, il canale in cui può
leggere e scrivere, e una password per il file. Crea il certificato con lo script ufficiale del pacchetto
(`makeCert.sh client`), lo registra con il comando della guida (`UserManager.jar certmod -g <canale>`) e
consegna un file `.p12` che contiene anche il certificato dell'autorità. Il programma **non è amministratore**
ed entra in quel solo canale. Non cambia di chi il server si fida e rifiuta i nomi che il TAK Server o lo
stack usano già. Premuto di nuovo con lo stesso nome consegna una copia nuova, senza rifare il certificato.
"**Revoca l'accesso a un programma**" (stessa pagina) lo cancella dagli utenti del TAK Server
(`certmod -D`): non ha più canali. Vale solo per i programmi creati da qui, non è una revoca e si torna indietro
ricreandolo con lo stesso nome; se il nome scritto non esiste, il risultato elenca i programmi che ci sono.
**Non ancora scritti**: la revoca, una nuova autorità intermedia.
**Mai provato su un TAK Server vero**: che un certificato registrato così, con gli utenti letti dal login,
entri davvero nel canale scritto. La guida (9.6) dice che sì, se il nome del programma non è un utente del
login con dei gruppi: in quel caso il TAK Server prende i gruppi registrati qui. Per questo un programma non
deve chiamarsi come un utente del portale.
Dal `2.0.0-alfa.22` crea e registra con `moduli/nucleo-tak/servizi/programmi.sh`, lo stesso file che usa
Node-RED (vedi sotto); i programmi hanno anche che cosa fanno nel canale (legge e scrive, solo scrive, solo
legge: `certmod -g`, `-ig`, `-og`, guida 18.3).

### Flussi di dati (Node-RED)

Dal `2.0.0-alfa.22` (modulo aggiuntivo "Flussi di dati (Node-RED)"): Node-RED 5, l'immagine ufficiale con
Node.js 24, senza flussi già fatti. Si installa dal "Catalogo dei moduli".

| Che cosa | Come |
|---|---|
| L'editor | `https://flussi.<dominio>`, dietro al login dello stack, solo per gli amministratori. Node-RED non ha un login suo: la sua porta (19480) è aperta solo sul server |
| I flussi e quello che ricordano | nella cartella dei dati dello stack (`<dati>/flussi/dati`), quindi nei backup; le credenziali scritte nei nodi sono cifrate con un segreto dello stack (`FLUSSI_CHIAVE_CREDENZIALI`), così restano leggibili dopo un aggiornamento o un ripristino |
| Le impostazioni (`settings.js`) | le riscrive lo stack a ogni installazione: niente notizie d'uso mandate fuori, niente "progetti", contesto salvato sul disco |
| Il contenitore | utente 1000 dell'immagine, senza privilegi, al massimo 1 GB di memoria |
| La versione | quella provata nella scheda (5.0.10); le nuove le propone la console, come per gli altri moduli |

Per un flusso che manda dati al TAK Server o li legge: "**Dai a Node-RED il certificato di un programma**".
Chiede il nome, il canale e che cosa fa nel canale (`scrive`, `legge`, `scrive e legge`); crea e registra il
programma come il pulsante del TAK Server, ma invece di un `.p12` da scaricare mette in `/certs` di Node-RED
`<nome>.pem`, `<nome>.key` (senza password: il nodo TLS di Node-RED non sa aprire un `.p12`) e `ca.pem`. Il
risultato dice che cosa scrivere nei nodi: indirizzo `takserver.<dominio>`, porta 8089, i tre file, "Verify
server certificate" acceso. Sul server takit di prima questo voleva dire tre comandi `openssl` nel terminale.
"**Rimuovi un certificato da Node-RED**" toglie i canali al programma (`certmod -D`) e i suoi file da Node-RED.
"**Controlla Node-RED**" dice versione, flussi, e per ogni certificato fino a quando vale, il canale e se da
dentro Node-RED il TAK Server lo accetta (`servizi/prova-collegamento.js`, che si collega come un flusso e non
manda niente).

Disinstallare Node-RED lascia i dati e i programmi nel TAK Server: si tolgono con "Togli un certificato a
Node-RED" prima, oppure dopo dalla pagina del TAK Server ("Revoca l'accesso a un programma").
**Mai provato su un server**: l'editor dietro al login (con il collegamento continuo che usa, "websocket"), un
flusso vero verso il TAK Server.

### Provare l'arruolamento di un utente senza un telefono

Pagina del TAK Server, "Prova l'arruolamento di un utente" (dal 18/11, console `2.0.0-alfa.7`). Si scrivono
il nome e la password di un utente; la console fa al TAK Server, dal server stesso, le domande che fa un
dispositivo quando si arruola, nello stesso ordine:

1. sulla porta dell'arruolamento (8446), con nome e password: "che cosa deve portare il mio certificato?".
   Qui il TAK Server controlla nome e password dove gli utenti stanno davvero (il login, attraverso l'elenco);
2. sulla stessa porta: "firmami questa richiesta di certificato". La richiesta e la sua chiave nascono in una
   cartella provvisoria;
3. sulla porta dei dispositivi (8443), con il certificato appena firmato: "quali canali ho?".

Il risultato dice se il TAK Server accetta nome e password, chi firma il certificato e fino a quando vale, e
quali canali dà all'utente. Dice anche se sulla porta dell'arruolamento manca il certificato pubblico (un
telefono, con il collegamento rapido, non si fiderebbe).

Non resta nulla: il certificato di prova viene tolto dall'elenco del TAK Server (lo fa il certificato dei
moduli, che è di amministratore) e la sua chiave viene cancellata. Non viene revocato: revocare cambia i file
dell'autorità, e un certificato di cui nessuno ha la chiave non serve a nessuno. Se toglierlo non riesce, il
risultato lo dice e dà il nome del dispositivo di prova (`takit-prova-...`) con cui riconoscerlo.

A che cosa serve: a sapere se il lato server è a posto senza un telefono in mano, e, quando un dispositivo non
riesce ad arruolarsi, a capire da che parte sta il guasto. La password dell'utente non viene conservata, non
compare nel risultato e non finisce nei registri. Le domande sono quelle del sorgente pubblico del TAK Server;
il programma è `moduli/nucleo-tak/azioni/prova-arruolamento.py`.

### Pulsanti che chiedono una password e lasciano un file

Dal formato 4 delle schede un pulsante può chiedere una password scelta sul momento e consegnare un file. Il
primo a usarlo è il TAK Server, con "Consegna il certificato dell'amministratore".

- La password si scrive due volte nella pagina, sotto la riga del pulsante. Mentre si scrive la pagina non si
  ridisegna.
- Viene controllata tre volte: nella pagina, dal servizio web (che risponde subito se non va bene) e da chi
  lavora, un attimo prima di lanciare il file.
- Arriva al file `.sh` sul suo ingresso, non sulla riga di comando. La richiesta che la contiene viene
  cancellata prima che il file parta. Non compare nei risultati, nello stato, nelle righe mostrate mentre il
  pulsante lavora.
- Un pulsante può chiedere insieme anche campi che non sono segreti (un nome, una riga di testo): quelli nel
  risultato si vedono. Lo usa "Crea o modifica un utente per l'arruolamento" del TAK Server.
- Il file consegnato sta in una cartella che legge solo il servizio web. Si scarica una volta sola, entro i
  minuti scritti nella scheda, e solo dalla pagina della console (un collegamento aperto da un altro sito non
  lo consuma). Poi viene cancellato dal server.
- Dalla `alfa.26` il file si dà a pezzi, leggendolo dal disco, e può essere grande quanto dice la scheda
  (`consegna.massimo_mb`, formato 11; senza, 64 MB). Se il collegamento cade a metà, il servizio web se ne accorge e
  il file resta: entro i suoi minuti si scarica di nuovo. Se invece è arrivato tutto e il browser non l'ha salvato,
  è consumato: si preme di nuovo il pulsante.
- Dalla `alfa.39` (24/11/2026, dal telefono: "da Chrome riesco a scaricarlo. Da Google no") la pagina aperta
  dentro un'app con un browser suo (l'app Google, Facebook, Instagram, LinkedIn, WeChat, LINE, le WebView di Android)
  non scarica: quei browser non salvano il file, e lo scaricamento lo consumerebbe. Al posto del pulsante dice di
  aprire la console in Chrome o Safari, con "Copia l'indirizzo della console": lì il file si trova nel Riepilogo,
  tra le "Ultime operazioni", finché non scade.
- Dal formato 11 una parte del nome la può scegliere il pulsante: un `*` in `consegna.nome` (per esempio
  `takit-*.tar.gz.gpg`). Il pulsante scrive il nome intero nel file indicato da `TAKIT_CONSEGNA_NOME`; la console lo
  accetta solo se rispetta il modello (al posto di `*` lettere, cifre, punti, trattini, al massimo 64 caratteri),
  altrimenti non consegna niente.

### Pulsanti che ricevono un file (formato 11)

Dalla `alfa.26` un pulsante può ricevere un file dal computer di chi amministra (voce `riceve` della scheda). Il
primo è "Carica un backup". Nella pagina il pulsante sta in una riga; premuto, si sceglie il file e si vede a che
punto è il caricamento, che si può interrompere. Intanto gli altri pulsanti aspettano.

- Il file lo riceve il servizio web (`PUT /api/carica`), in una cartella sua: nome e grandezza come dice la scheda,
  e ne calcola l'impronta. Non lo apre. Poi mette in coda il pulsante; se nel frattempo è partito un altro lavoro (il
  giro di notte), il pulsante parte dopo: il file non si butta.
- Chi lavora ricontrolla nome e grandezza sulla scheda, copia il file in una cartella dove scrive solo
  l'amministratore e controlla che la copia sia quella mandata (grandezza e impronta). Il pulsante la riceve in
  `TAKIT_FILE` (permessi 600), con il nome originale in `TAKIT_FILE_NOME`. **Che cosa contiene lo controlla il file
  del pulsante.** Quello che il pulsante non sposta al suo posto viene cancellato alla fine.
- Un pulsante che riceve un file non chiede altri campi, non consegna file, non vuole conferma e non lo preme lo
  stack da solo.

**Installare un'estensione vuol dire fidarsi di chi l'ha scritta.** I suoi pulsanti girano come amministratore,
come quelli dello stack. Le regole sopra impediscono gli errori e gli abusi dalla pagina, non proteggono da
un'estensione scritta male o in malafede.

### Pulsanti che lo stack preme da solo, ogni notte

Un pulsante la cui scheda dice `ogni_notte` resta un pulsante normale, ma in più lo stack lo preme da solo
ogni notte alle 4:30, dopo il backup. Nella pagina, sotto la sua descrizione, è indicato.

- Il servizio di sistema `takit-notte` lancia `takit_console.py notte`, che mette in coda una richiesta per
  ogni pulsante di questo tipo dei moduli installati. Le esegue chi lavora, come le altre: se la console è
  occupata aspettano il loro turno.
- Se il pulsante non aveva niente da fare, non resta scritto nulla. Se ha fatto qualcosa, o non c'è riuscito,
  il risultato compare tra le operazioni con "lo stack, automaticamente" al posto del nome di una persona.
- Se a quell'ora il server è spento, il giro salta alla notte dopo.

Per vedere se e quando è partito: `systemctl list-timers takit-notte.timer`.

## Aggiornare lo stack su un server

Dalla console: pagina "Sistema", **"Aggiorna lo stack all'ultima versione"** (dal 18/11). È lo stesso
comando di prima, `aggiorna.sh`, lanciato da chi lavora: scarica la versione nuova, rimette a posto i servizi
di sistema dello stack e riavvia la console (la pagina si ferma qualche secondo e riprende da sola; chi è
entrato dall'accesso diretto deve riscrivere la password). Non
tocca i dati, i segreti né la password dell'accesso diretto. Prima controlla che sul
disco ci sia spazio. Alla fine dice che cosa è cambiato e, **se è cambiato il modo in cui un modulo acceso
è installato** (un file della sua cartella `servizi`), che la sua installazione si rifà da sola. Se sono cambiati
solo i suoi pulsanti o la sua scheda non c'è niente da fare: quelli vengono letti dal disco ogni volta.

**Dopo l'aggiornamento** (dalla `alfa.39`; 24/11/2026: "l'aggiornamento delle installazioni deve partire in
automatico dopo un aggiornamento dello stack"): chi esegue i pulsanti riparte con il codice nuovo, vede che la
versione dello stack non è più quella con cui era partito l'ultima volta (la annota in `servizio/stack-al-lavoro.txt`)
e mette in coda, nell'ordine in cui i moduli si accendono, "Aggiorna l'installazione" dei moduli accesi i cui file
di `servizi/` sono cambiati, e poi "Controlla gli aggiornamenti", che ricontrolla con i controlli nuovi le versioni
dei moduli trovate prima. Nel Riepilogo una riga dice quali installazioni si stanno rifacendo; nelle "Ultime
operazioni" sono premute da "lo stack, automaticamente". Se una non riesce resta in "Da fare", con il pulsante per
riprovare, e arriva un'email. Un modulo spento si rifà quando lo si riaccende. Vale anche per `aggiorna.sh` lanciato
dal terminale: alla fine fa partire chi esegue i pulsanti. La prima volta che parte la `alfa.39` annota soltanto la
versione.

**Il TAK Server** rifatto può ripartire (due-cinque minuti con i telefoni scollegati), e chi amministra deve saperlo
prima. Dalla `alfa.40` lo guarda il pulsante stesso, nel momento in cui viene premuto (dal Riepilogo o dalla pagina
Sistema): chiede al repository che cosa cambierà e, se la versione nuova cambia l'installazione di un TAK Server
acceso, **la prima volta non aggiorna**: lo dice nel risultato e annota per quale installazione l'ha detto
(`<lavoro>/stack-avvisato.txt`). Premuto di nuovo, parte. La `alfa.39` chiedeva conferma nel Riepilogo in base al
controllo di ogni mattina: ma lo stack si aggiorna di solito appena esce una versione, che quel controllo non ha
ancora visto, e dalla pagina Sistema non chiedeva niente. `aggiorna.sh` dal terminale non chiede: chi lo lancia da lì
lo sa.

Chi esegue i pulsanti, finito l'aggiornamento, si rilancia da solo: così le schede
nuove le legge il codice nuovo (dal `2.0.0-alfa.9`; prima, dopo un aggiornamento che portava un formato nuovo
delle schede, la console mostrava per due minuti "le schede hanno errori"). Sul server di prova dura quattro secondi. Mentre lavora
la pagina mostra le righe di `aggiorna.sh` (dal `2.0.0-alfa.6`).

**Quando la console non risponde alla pagina** (dal `2.0.0-alfa.6`): dopo otto secondi al posto del cerchio
compare il cartello "La pagina non riceve più risposta dalla console", con da quanto, il motivo (spenta o in
ripartenza, collegamento che non riesce, login da rifare) e il pulsante "Ricarica la pagina". La pagina
intanto riprova da sola; una domanda che non torna entro 20 secondi viene lasciata e rifatta. Se la risposta
è "accesso richiesto" (codice 403) la pagina torna alla porta. L'operazione che si stava aspettando viene ricordata dalla
scheda del browser e si ritrova dopo un ricaricamento.

Che una versione nuova è uscita lo dice il Riepilogo: lo guarda il controllo di ogni mattina (e il pulsante
"Controlla gli aggiornamenti"), con `git fetch`, senza cambiare i file.

**Nel rapporto per l'assistenza** (dal 18/11) ci sono anche le ultime 14 operazioni della console, dalla più
recente: quando, chi le ha premute (una persona, lo stack di notte, lo stack per rimedio), se sono riuscite e
le righe "In breve" del risultato.

**La guardia** (dal 18/11): dopo ogni giro di sorveglianza `takit_console.py guardia` guarda se un modulo ha
un controllo in più che non va da due giri e un rimedio nella scheda, e in quel caso mette in coda quel
pulsante, con le protezioni contro i rimedi a catena. Nelle "Ultime operazioni" compare premuto da "lo stack,
da solo". Quando sono stati premuti i rimedi è scritto in `<lavoro>/rimedi.json`.

Se la console non si apre, resta il comando nel terminale: `sudo bash /opt/takit-stack/aggiorna.sh`.

"Crea la memoria di scambio", nella stessa pagina, dà al server 4 GB di riserva sul disco per i picchi di
memoria (`moduli/sistema/azioni/memoria-di-scambio.sh`): file `/swapfile`, riga in `/etc/fstab` perché resti
dopo un riavvio, `vm.swappiness=10`. Se c'è già non cambia nulla; su un server nuovo la crea `installa.sh`.

"Riavvia il server", tra le azioni delicate della stessa pagina, chiede il riavvio tra un minuto: serve quando
il Riepilogo dice che il server va riavviato dopo un aggiornamento di sicurezza del sistema.

## Provarla su un computer

Non serve nessun servizio vero. Si prepara un file dell'impianto che usa una cartella temporanea, poi:

```
python3 console/takit_console.py stato --impianto impianto.json                         # lo stato, in testo
python3 console/takit_console.py anteprima --impianto impianto.json --esce pagina.html  # la pagina in un file solo
```

L'anteprima è la stessa pagina con dentro lo stato di quel momento: si apre con un doppio clic, i pulsanti si
vedono ma non fanno nulla.

Come si scrive il testo che un pulsante stampa perché la pagina lo mostri bene:

| Riga | Come compare |
|---|---|
| `== Titolo` | Un titolo |
| `✔ testo` | Una riga riuscita |
| `! testo` | Un avviso |
| `ERRORE: testo` | Un errore |
| `  nome: valore` | Una voce con il suo valore |
| `== In breve` | Le righe sotto sono quelle mostrate subito; il resto finisce nei dettagli |

## Che cosa manca

- **Provarla su un server**: il motore scrive i suoi servizi di sistema e il blocco dell'ingresso con il login,
  ma la prima installazione vera si fa in laboratorio.
- **Pulsanti che chiedono di scegliere da un elenco** e **pulsanti che mostrano codici una volta sola**. La
  console di `Takit-admin` li ha; qui arrivano con i moduli che ne hanno bisogno (certificati, ICARO). Ci sono
  già i pulsanti che chiedono una password e consegnano un file.

## Il rapporto per l'assistenza

Nella pagina Sistema, "Prepara un rapporto per l'assistenza" raccoglie in un file di testo quello che
serve a capire un guasto senza aprire il terminale: memoria e disco, stato, riavvii e consumo dei contenitori,
la salute del login e del suo elenco, il TAK Server chiamato in più modi (dal server e da dentro il portale),
che cosa sta facendo il TAK Server in quel momento, le ultime righe dei registri. Non cambia nulla; ogni
pezzo ha un tempo massimo, quindi il rapporto esce anche se qualcosa non risponde (può volerci qualche
minuto). Dal file vengono tolti tutti i valori del file dei segreti e tutto quello che somiglia a una
password o a una chiave; restano nomi di utenti, indirizzi e righe dei registri: va mandato solo a chi cura
lo stack. Il file si scarica una volta sola, entro mezz'ora.

Dalla `alfa.33` in testa c'è anche **"che cosa è cambiato sul server negli ultimi 7 giorni"**, dal più recente:
aggiornamenti dello stack (dal registro dei movimenti di git), moduli installati o aggiornati, contenitori rifatti
o ripartiti, pacchetti del sistema installati o aggiornati (anche quelli che Ubuntu installa da solo di notte,
`/var/log/apt/history.log`), accensioni del server (`journalctl --list-boots`), file di impostazione cambiati
(impianto, segreti, Caddyfile, `CoreConfig.xml`, `fed-truststore.jks`, ssh, chiavi, fail2ban): dei file solo
quando, mai il contenuto. Il 20/11 "dopo l'ultimo aggiornamento succede questo" si è capito mettendo in fila proprio
queste cose.

Dalla 2.6.2 (14/12/2026):

- nei registri del TAK Server i collegamenti sulla porta dei telefoni senza un certificato valido (programmi che
  esplorano internet) non si elencano più uno per uno: si contano per indirizzo in una riga in fondo. Dalla 2.7.1
  anche quelli interrotti prima di presentare un certificato ("Connection reset by peer"). Se un indirizzo è di un
  telefono dell'organizzazione, quel telefono non è riuscito a presentare il suo certificato;
- se l'Hub di ICARO è installato c'è la sezione "Hub di ICARO": il risultato di "Controlla l'Hub di ICARO" e gli
  errori delle ultime 24 ore di ogni suo contenitore. I registri completi per il gestore di ICARO restano nella
  "Diagnosi per il gestore di ICARO". Dalla 2.7.1 i lavori riusciti di ICARO, che nel loro esito scrivono
  `"error": null`, non risultano più tra gli errori; le barre di avanzamento dei download non sporcano l'elenco; le
  richieste di file che non ci sono (per esempio le carte Topo Alpi) si contano per file.

Dalla 2.7.1 (16/12/2026) c'è anche la sezione "Sorveglianza": quando è stato fatto l'ultimo giro, quello che non è a
posto (per intero, con il testo del controllo), i moduli non misurati, quanti moduli e controlli del server sono a
posto, e se gli avvisi per posta sono in pausa. Così il rapporto serve anche per un controllo generale.
