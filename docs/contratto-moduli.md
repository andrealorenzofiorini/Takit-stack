# Il contratto dei moduli

Ogni modulo ha una cartella `moduli/<nome>/` con dentro una scheda, `modulo.json`. La scheda è il contratto tra
il modulo e il resto dello stack: chi la legge sa cosa aspettarsi senza aprire il codice del modulo.

I formati sono venti e valgono tutti. Il formato 1 è la scheda di base: tutte le voci della tabella sono
obbligatorie; un elenco può essere vuoto. Il formato 2 aggiunge due voci facoltative, `azioni` e `pagina`,
descritte più sotto. Il formato 3 aggiunge le voci che servono a una macchina: come si misura il modulo, dove
stanno i suoi dati, quali servizi accende. Il formato 4 permette a un pulsante di chiedere qualcosa
all'amministratore e di lasciargli un file da scaricare. Il formato 5 permette a una pagina dietro al login di
lasciare aperti alcuni percorsi a chi non è entrato. Il formato 6 permette a un modulo di avere un controllo in
più e un rimedio che lo stack preme da solo. Il formato 7 permette a un pulsante di chiedere una password che
esiste già e un nome utente. Il formato 8 permette a un modulo di avere servizi del server (unità di systemd)
invece che di Docker, installati e tolti da file suoi, e un sottodominio per ogni voce di un elenco che il modulo
tiene aggiornato. Il formato 9 permette a un dato esportato di dire come si rimette da un backup (`rimetti`) e a un
pulsante di lavorare più a lungo (`minuti_massimi`). Il formato 10 permette a un pulsante di chiedere certificati
pubblici (l'autorità di un altro server) e un elenco di canali del TAK Server. Il formato 11 permette a un pulsante di
ricevere un file dal computer di chi amministra (`riceve`) e di consegnarne uno grande con una parte del nome scelta da
lui (`consegna.massimo_mb` e `*` nel nome). Il formato 12 permette ai servizi di dire in quali file scrivono i loro
registri (`servizi.registri`). Il formato 13 permette a un modulo con una versione di dire come si controlla se una
versione nuova è compatibile con lo stack (`versione.prova`), prima di proporla. Il formato 14 permette di dire che un
programma si aggiorna una versione principale alla volta (`versione.novita.passo`). Il formato 15 permette a un
pulsante di dire che è una prova del suo modulo (`collaudo`) e a un file da scaricare di restare anche quando il
pulsante non riesce (`consegna.sempre`). Il formato 16 permette a una pagina dietro al login di dire dove si chiede
un account (`registrazione`). Il formato 17 permette a un campo `canali` di un pulsante di farsi ricordare
(`ricorda`). Il formato 18 permette a una pagina di avere altri pulsanti "Apri" (`pagina.altre`), a un modulo di
prendere le sue versioni da un registro privato di immagini (`versione.novita.registro`) e a un modulo con Docker di
avere un file che toglie quello che ha messo fuori dai suoi contenitori, quando lo si disinstalla (`servizi.togli`). Il
formato 19 permette a un pulsante di avere una scorciatoia (`scorciatoia`): sul telefono è una tessera in cima alla
pagina del modulo. Il formato 20 permette a una pagina di far servire alcuni suoi percorsi da un altro modulo
(`percorsi`). Ogni formato tiene tutto
quello dei precedenti. Una
scheda vecchia non va riscritta: si passa al formato successivo solo quando servono le sue voci.

Per la guida passo passo vedi [aggiungere-un-modulo.md](aggiungere-un-modulo.md).

## Le voci di un modulo

| Voce | Cosa contiene |
|---|---|
| `formato` | Un numero da `1` a `20` |
| `id` | Il nome del modulo: lettere minuscole, cifre, trattini. Uguale al nome della cartella |
| `nome` | Il nome che si legge nella console |
| `descrizione` | Una o due frasi, in parole semplici, scritte come dice `docs/testi.md` |
| `tipo` | `servizio` (lo stack lo accende), `strumento` (un programma di gestione), `esterno` (gira su una macchina di altri: lo stack ne tiene solo il collegamento) |
| `stato` | `previsto`, `in-lavorazione`, `pronto`: a che punto è **in questo stack** |
| `oggi` | Non serve più (dal 10/12/2026): diceva chi faceva quel lavoro sul server da cui lo stack è nato. Una scheda scritta prima può averla ancora: non si guarda e non si mostra |
| `origine` | Da dove viene: `progetto`, `indirizzo`, `licenza`, `uso` |
| `richiede` | I moduli che devono esserci perché questo parta |
| `offre` | Le interfacce che questo modulo mette a disposizione |
| `usa` | Le interfacce di cui non può fare a meno |
| `usa_se_presente` | Le interfacce che usa solo se ci sono (per esempio la posta sul nodo da campo) |
| `indirizzi` | I sottodomini e le porte che occupa, e come ci si entra |
| `segreti` | I **nomi** dei segreti di cui ha bisogno. Mai i valori |
| `dati` | Che cosa va salvato nelle copie, e cosa si perde senza |
| `controllo` | Come si capisce da fuori se funziona |

### `origine.uso`

| Valore | Significato |
|---|---|
| `immagine-ufficiale` | Si usa l'immagine pubblicata dal progetto, a una versione precisa |
| `pacchetto-ufficiale` | Si usa un pacchetto che l'amministratore scarica dal sito ufficiale (TAK Server) |
| `sorgente-ufficiale` | Il progetto non pubblica un'immagine: la si costruisce sul server dal suo codice, a una versione precisa e senza modificarlo (TAK Portal) |
| `richiamato` | Codice nostro che vive in un altro repository (`Takit-admin`, `mesh2tak`) |
| `servizio-esterno` | Non si installa: ci si collega |
| `da-scrivere` | Non esiste ancora |

### `indirizzi`

Ogni voce ha `tipo` (`sottodominio` o `porta`), `valore` e `accesso`:
`pubblico`, `login`, `login-amministratori`, `certificato`, `chiave-ssh`.

Un modulo che usa l'interfaccia `tak-dati` e deve dare a un suo programma un certificato per il TAK Server
(Node-RED, per i suoi flussi) usa `moduli/nucleo-tak/servizi/programmi.sh`, dopo `comune.sh` e
`per-i-servizi.sh` dello stesso modulo: `nome_libero_per_un_programma`, `crea_il_programma`,
`registra_il_programma NOME CANALE entrambi|scrive|legge CHI`, `togli_il_programma`. È lo stesso file dei
pulsanti del TAK Server; i dati per il certificato li prende dall'autorità che firma.

Dal formato 8 c'è anche il tipo `sottodomini`: un indirizzo per ogni voce di un elenco che il modulo installato
scrive e tiene aggiornato (la rete radio: una pagina per ogni gateway). Ha solo `valore` (il prefisso con un
asterisco, per esempio `meshtastic-*`), `accesso` (`login` o `login-amministratori`) ed `elenco` (il nome del
file `.json` nella cartella dei dati del modulo, `$TAKIT_DATI/<modulo>/`). Il file è
`{"formato": 1, "pagine": [{"nome": "casa", "porta": 19443}]}`: per ogni voce l'ingresso pubblica
`meshtastic-casa.<dominio>` dietro al login, verso `https://127.0.0.1:19443` del server (un servizio in https con
un certificato suo, per esempio un tunnel). Il nome segue le regole di un nome di gateway (minuscole, cifre,
trattini, al massimo 20); al massimo 50 voci; le voci sbagliate si saltano. Verso quella porta passa solo il nome
di chi è entrato (`X-Authentik-Username`): niente cookie, niente credenziali, nessun'altra intestazione del login,
perché dall'altra parte c'è un apparato fuori dal server. Nel login quelle pagine sono applicazioni nascoste
(non compaiono nella pagina iniziale); quelle che escono dall'elenco escono anche dal login. Quando l'elenco
cambia, il modulo chiede alla console di rileggerlo: `takit_console.py chiedi --impianto <file> --modulo sistema
--azione rileggi-indirizzi --utente <chi>` (come amministratore del server). Il prefisso non può coincidere con
un sottodominio fisso di un altro modulo.

### `controllo`

`tipo` è `tcp`, `http`, `stato` (si guarda un dato che il modulo scrive, per esempio la data dell'ultima copia)
o `nessuno`. `bersaglio` dice che cosa si controlla.

### `azioni` (formato 2, facoltativa)

I pulsanti del modulo nella console. Ogni pulsante lancia un file `.sh` che sta nella cartella del modulo.

| Voce | Cosa contiene |
|---|---|
| `id` | Il nome del pulsante: lettere minuscole, cifre, trattini. Unico dentro il modulo |
| `nome` | Il testo del pulsante: verbo e oggetto, come "Riavvia il server" (`docs/testi.md`) |
| `descrizione` | Una riga che dice che cosa fa. Può essere vuota |
| `file` | Il file da lanciare, dentro la cartella del modulo. Per esempio `azioni/controlla.sh` |
| `argomenti` | Gli argomenti fissi passati al file, della forma `--parola` o `--parola=valore`. Può essere vuoto |
| `evidenza` | Facoltativa. `true` per il pulsante principale del modulo, mostrato grande |
| `conferma` | Facoltativa. La frase mostrata prima di procedere: il pulsante finisce tra le "Azioni delicate" |
| `minuti_massimi` | Facoltativa, dal formato 9. Per quanti minuti il pulsante può lavorare, da 16 a 90 (senza, 15 come tutti). Per un lavoro lungo come rimettere un backup |

Al massimo 16 pulsanti per modulo (12 fino alla alfa.49). In un pulsante una voce sconosciuta è un errore, non un avviso: gira come
amministratore, quindi niente si ignora in silenzio. Le regole complete sono in [console.md](console.md).

#### Pulsanti che chiedono qualcosa, lasciano un file o ne ricevono uno (formati 4 e 11)

Voci facoltative in più dentro un pulsante.

| Voce | Cosa contiene |
|---|---|
| `chiede` | Da 1 a 8 campi che la console chiede all'amministratore prima di lanciare il file. Ogni campo ha `id`, `nome` (l'etichetta), `descrizione` (una riga di aiuto, anche vuota) e `tipo` |
| `consegna` | Il file che il pulsante lascia da scaricare: `nome` (il nome con cui viene scaricato; dal formato 10 può contenere una volta `{dominio}`, che la console sostituisce con il dominio del server, per esempio `federazione-{dominio}.pem`; dal formato 11 una volta `*`, non all'inizio: la parte che sceglie il pulsante, scrivendo il nome intero nel file indicato da `TAKIT_CONSEGNA_NOME`, per esempio `takit-*.tar.gz.gpg`), `descrizione`, `minuti` (da 1 a 60: per quanto resta disponibile) e, dal formato 11, `massimo_mb` (da 1 a 20480: quanto può essere grande il file; senza, 64) |
| `ogni_notte` | Si scrive `true`. Il pulsante lo preme anche lo stack, da solo, ogni notte alle 4:30 (solo se il modulo è installato). Non può avere `chiede`, `consegna` o `conferma`: di notte non c'è nessuno a rispondere |
| `riceve` | Dal formato 11. Il file che il pulsante riceve dal computer di chi amministra: `nome` (che cos'è, per esempio `un backup`), `prefisso` ed `estensione` del nome del file (per esempio `takit-` e `.tar.gz.gpg`), `massimo_mb` (da 1 a 20480). La console controlla nome, grandezza e che il file arrivato sia quello mandato; il pulsante lo riceve in `TAKIT_FILE` (il nome originale in `TAKIT_FILE_NOME`) e **deve controllare lui che cosa contiene**. Quello che non sposta viene cancellato. Non può avere `chiede`, `consegna`, `conferma` o `ogni_notte` |

I tipi di campo:

| `tipo` | Che cosa si scrive |
|---|---|
| `password-nuova` | Una password scelta in quel momento. Si scrive due volte; almeno 12 caratteri, non ovvia, solo lettere senza accento, cifre, spazi e segni della tastiera. Non viene conservata |
| `testo` | Una riga semplice: lettere senza accento, cifre, spazi, punto e trattino, al massimo 64 caratteri |
| `nome` | Un nome senza spazi, da 5 a 40 caratteri: lettere senza accento, cifre e trattini. Due campi `nome` nella stessa domanda non possono avere lo stesso valore |
| `paese` | La sigla di due lettere maiuscole di un paese (`IT`) |
| `password` (formato 7, solo nei pulsanti) | Una password che esiste già, per esempio quella di un utente da provare. Si scrive una volta sola e si prende com'è, anche con lettere accentate: non è una password da scegliere, quindi non ha regole. Non viene conservata e non compare in nessun risultato |
| `utente` (formato 7, solo nei pulsanti) | Un nome utente come li fanno il login e il portale: da 4 a 64 caratteri tra lettere senza accento, cifre, punto, trattino e trattino basso |
| `email` (formato 7, solo nei pulsanti) | Un indirizzo email |
| `indirizzi` (formato 7, solo nei pulsanti) | Da uno a dieci indirizzi email, separati da una virgola |
| `riga` (formato 7, solo nei pulsanti) | Una riga scritta di seguito, senza spazi e senza lettere accentate: un nome utente dato da un altro servizio, un codice |
| `canali` (formato 10, solo nei pulsanti) | Da uno a dieci canali del TAK Server, separati da una virgola, scritti come li scrive il TAK Server (lettere senza accento, cifre, spazi, punti, trattini e trattini bassi; per il gruppo `tak_PROVA Squadra` il canale è `PROVA Squadra`). Arriva al file com'è stato scritto |
| `certificato` (formato 10, solo nei pulsanti) | Uno o più certificati pubblici, fino a dieci: per esempio l'autorità di un altro server. Si incolla il testo da `-----BEGIN CERTIFICATE-----` a `-----END CERTIFICATE-----` o si sceglie il file (`.pem`, `.crt`, `.cer`, anche binario). La pagina rifiuta una chiave privata incollata per sbaglio e manda solo i certificati: al file arrivano **su una riga**, come base64 (DER) separati da una virgola. Uno solo per pulsante. La console controlla che siano certificati interi; che cosa sono (un'autorità, un server) lo deve controllare il file del pulsante |

Un campo può avere un `esempio`: la pagina lo mostra in grigio dentro il campo vuoto. Quello che si scrive
nei campi che non sono segreti resta nella pagina finché è aperta: se il pulsante non riesce per un errore di
battitura, riaprendolo si corregge quello e non si riscrive tutto. Le password non restano mai.

**Un segreto scritto da una persona e conservato dal modulo** (per esempio la chiave di un fornitore) può
contenere solo lettere senza accento, cifre e i segni `. _ ~ + = @ : / -`. Il file dei segreti viene dato
così com'è anche a Docker, per tutti i moduli: una virgoletta, un dollaro o uno spazio in una riga li
fermerebbe tutti. Lo controlla `cambia_segreti` in `strumenti/impianto.py`, che è il solo modo di scriverli.

Niente lettere accentate, da nessuna parte: quello che si scrive finisce dentro file e certificati che vengono
letti da programmi diversi, e le lettere accentate non le leggono tutti allo stesso modo. Un campo può avere anche
la voce `esempio`, mostrata dentro la casella vuota. Al massimo 8 campi.

Un pulsante con `ogni_notte` riceve la variabile `TAKIT_DI_NOTTE=1` quando lo preme lo stack. La regola per
chi scrive il file: di notte, **se non c'è niente da fare si esce con 0 senza scrivere nulla**. Così la console
non registra niente, e nell'elenco delle operazioni restano solo le notti in cui il pulsante ha fatto qualcosa
(lo dice) o non c'è riuscito (esce con un codice diverso da 0). Premuto a mano, risponde sempre.

Tutti i file di un modulo (i passi `prepara` e `dopo`, i pulsanti) ricevono anche
`TAKIT_INTERFACCE_PRONTE`: le interfacce offerte dai moduli installati su questo server, separate da uno
spazio. Serve a un modulo che si comporta in due modi secondo quello che trova: il TAK Server legge utenti e
gruppi dall'elenco del login solo se `ldap` è tra quelle pronte, altrimenti resta con i suoi. Le regole di
un'interfaccia (nomi, porte, segreti) stanno nella sua descrizione, in `moduli/interfacce.json`.

**La posta, per un programma che manda email da solo** (5/12/2026). Un modulo che manda avvisi passa dalla posta
dello stack (`strumenti/posta.py manda`) e non deve sapere niente del fornitore. Un programma che le email le manda
da sé, con le sue impostazioni (Authentik, TAK Portal), riceve invece le coordinate del fornitore: quando la posta
dello stack è impostata e va verso un fornitore con il collegamento cifrato, i passi `prepara` e `dopo`, i pulsanti
e il file dell'ambiente di Docker hanno `TAKIT_POSTA_SERVER`, `TAKIT_POSTA_PORTA`, `TAKIT_POSTA_SICUREZZA`
(`starttls` o `ssl`), `TAKIT_POSTA_TLS` e `TAKIT_POSTA_SSL` (`true`/`false`, per chi vuole due interruttori) e
`TAKIT_POSTA_MITTENTE`. Nome utente e chiave del fornitore restano segreti: `POSTA_UTENTE` e `POSTA_PASSWORD`, dal
file dei segreti (in un file di Docker `${POSTA_PASSWORD:-}`, nei passi con `sed` su `$TAKIT_SEGRETI`). Senza posta
le variabili non ci sono. Un programma così prende la posta quando si installa: chi lo aggiunge lo scrive in
`CHI_LA_PRENDE_INSTALLANDOSI` (`strumenti/posta.py`), e la console ne rifà l'installazione da sola quando la posta
cambia o si toglie. Oggi sono il login e il portale.

Come arrivano al file `.sh`:

- i campi arrivano **sull'ingresso** del file, uno per riga, nell'ordine in cui sono scritti nella scheda
  (in bash: `IFS= read -r password`). Non passano dalla riga di comando né dalle variabili d'ambiente;
- il file da consegnare va scritto nel percorso che la console dà in `$TAKIT_CONSEGNA`. Se il file `.sh` esce
  con 0 senza averlo scritto, il pulsante risulta fallito.

Che cosa garantisce la console: una password scritta in un campo non resta in nessun file del server e viene
tolta da ogni testo mostrato (gli altri campi, che non sono segreti, possono comparire nel risultato: per
esempio il nome dell'utente appena creato); il file consegnato si scarica **una volta sola**, solo dalla pagina
della console, entro i minuti dichiarati, poi viene cancellato; premere di nuovo il pulsante annulla il file
precedente.

### `pagina` (formato 2, facoltativa)

La pagina propria del modulo: nella console diventa il collegamento "Apri".

| Voce | Cosa contiene |
|---|---|
| `nome` | Il testo del collegamento |
| `sottodominio` | Uno dei sottodomini scritti in `indirizzi`. L'indirizzo intero lo compone la console con il dominio del server |
| `indirizzo` | In alternativa a `sottodominio`: un indirizzo `https://` scritto per intero |

### `icona` (formato 2, facoltativa)

Il disegno del modulo nella console. È uno di questi nomi: `porta`, `chiave`, `server`, `persone`, `busta`,
`schermo`, `archivio`, `occhio`, `antenna`, `telefono`, `flusso`, `mappa`, `video`, `nodi`, `nuvola`, `cubo`,
`lucchetto`.
Senza questa voce il modulo ha il disegno generico (`cubo`).

### Voci per la macchina (formato 3, tutte facoltative)

| Dove | Voce | Cosa contiene |
|---|---|---|
| `controllo` | `porta` | Per i controlli `tcp` e `http`: la porta, su questo server, a cui il modulo deve rispondere |
| `controllo` | `percorso` | Per i controlli `http`: la pagina da chiedere. Se manca è `/` |
| `controllo` | `file` | Per i controlli `stato`: un file `.sh` del modulo. Esce con 0 se va bene; l'ultima riga dice perché |
| ogni voce di `dati` | `percorso` | Dove sta il dato, dentro la cartella dei dati del modulo (`<dati>/<modulo>/...`) |
| ogni voce di `dati` | `esporta` | In alternativa: un file `.sh` del modulo che scrive il dato in `$TAKIT_COPIA_CARTELLA` (per i database) |
| una voce di `dati` con `esporta` | `rimetti` (formato 9) | Un file `.sh` del modulo che rimette quel dato da un backup. Lo lancia il ripristino a modulo spento, con `$TAKIT_COPIA_CARTELLA` = la cartella con quello che `esporta` aveva lasciato; esce con 0 se è riuscito, e se non riesce deve lasciare il dato di prima com'era. Per un database PostgreSQL in un contenitore c'è `strumenti/rimetti-database.sh` (carica in un database nuovo, scambia solo se è riuscito). Senza `rimetti` un backup con quel modulo non si rimette: il ripristino lo dice prima di cominciare. Un dato con `percorso` lo rimette lo stack, con proprietari e permessi |
| ogni sottodominio di `indirizzi` | `porta_locale` | La porta, su questo server, a cui l'ingresso manda chi arriva a quell'indirizzo |
| un sottodominio di `indirizzi` con accesso `certificato` | `certificato_pubblico` (formato 4) | Si scrive `true`. Il modulo risponde da solo sulle sue porte, ma gli serve un certificato pubblico (Let's Encrypt) per quel nome: l'ingresso lo ottiene e lo rinnova, senza mandare niente a nessuna porta. I file del modulo lo trovano in `$TAKIT_CERTIFICATI_PUBBLICI/<chi lo ha rilasciato>/<nome>/<nome>.crt` e `.key`. Che cosa farne lo decide il modulo |
| un sottodominio di `indirizzi` con accesso `login` o `login-amministratori` | `aperti` (formato 5) | Un elenco, da 1 a 12, di percorsi che restano aperti a chi non è entrato (una richiesta di accesso, un'immagine). Un percorso inizia con `/` e può finire con `*` ("tutto quello che inizia così"); non può essere l'intera pagina. L'ingresso li manda al modulo senza chiedere al login, e senza nessuna delle intestazioni che dicono chi è entrato |
| `controllo` di tipo `tcp` o `http` | `in_piu` (formato 6) | Un file `.sh` del modulo, lanciato solo se la porta o la pagina rispondono: esce con 0 se va tutto bene e dice perché nell'ultima riga. Serve per un pezzo del modulo che può guastarsi mentre il resto risponde (l'elenco di utenti e gruppi del login). Se non va, il modulo risulta "da guardare" |
| `controllo` con `in_piu` | `rimedio` (formato 6) | L'`id` di un pulsante dello stesso modulo, senza `chiede`, `consegna` e `conferma`. Quando il controllo in più non va da due giri di sorveglianza, lo stack lo preme da solo (`takit_console.py guardia`, dopo ogni giro). Non lo preme a server acceso da meno di 15 minuti, a meno di 15 minuti dal rimedio precedente, più di 3 volte in 24 ore, o mentre la console sta già lavorando |
| scheda | `servizi.file` | Il file Docker Compose del modulo, dentro la sua cartella |
| scheda | `servizi.prepara`, `servizi.dopo` | File `.sh` del modulo che il motore lancia prima e dopo l'accensione, come amministratore: per quello che Docker Compose da solo non sa fare (aprire un pacchetto, creare certificati, registrare un amministratore). Devono potersi rilanciare senza danni |
| scheda | `servizi.accesso_protetto` | Solo per il modulo che fa il login: la porta a cui l'ingresso chiede se uno è entrato |
| scheda | `versione.prova` (formato 13) | Il file che controlla se una versione nuova del modulo è compatibile con lo stack (`file`) e per quanto può lavorare (`minuti`, da 1 a 30; senza, 10). È un controllo **leggero**: non accende nulla e non usa la memoria del server; parte da solo subito dopo il controllo degli aggiornamenti. Il motore lo lancia con `TAKIT_VERSIONE_DA_PROVARE`, `TAKIT_VERSIONE_IN_USO`, `TAKIT_VERSIONE_PROVATA` e `TAKIT_PROVA` (una cartella vuota, solo sua, che alla fine cancella). Esce con 0 se la versione è compatibile, 1 se non lo è, 4 se il controllo leggero non basta a dirlo ("da verificare"), un altro numero se non si è potuto fare (si riprova la notte dopo); il motivo, in una riga, in `$TAKIT_PROVA/esito.txt`. Dalla 2.12.0 dello stack può lasciare anche `$TAKIT_PROVA/novita.txt`: le novità della versione, per un programma che non ha i rilasci su GitHub (testo libero, un punto per riga o per voce di elenco; la prima riga può essere `data: giorno/mese/anno`); la console le fa leggere prima dell'aggiornamento. `a_fondo`, se c'è, dice che lo stesso file sa anche **provare la versione su una copia** del modulo: la memoria libera che serve (`memoria_mb`, fino a 16384) e per quanto (`minuti`, da 1 a 120; senza, 30). Quella prova parte a mano ("Prova su una copia") e, con `di_notte: true`, **anche da sola di notte** per le versioni "da verificare", ma solo con il server libero (memoria libera senza contare quella di scambio, più 1 GB di margine; carico basso): altrimenti si rimanda alla notte dopo. Parte con `TAKIT_PROVA_A_FONDO=1` e `TAKIT_PROVA_PROGETTO` (il progetto Docker della copia, che il motore spegne e toglie alla fine comunque vada). Si installano solo le versioni compatibili |
| scheda | `servizi.registri` (formato 12) | Da 1 a 10 file di registro dentro `<dati>/<modulo>`, anche con `*` e `?` (per esempio `pacchetto-aperto/tak/logs/takserver*.log`), senza `/` iniziale né `..`. Li legge "Mostra solo gli errori" insieme all'uscita dei contenitori: servono ai programmi che scrivono i loro errori nei file. Vale anche con `servizi.sistema` |
| scheda | `servizi.sistema`, `servizi.togli` (formato 8) | Al posto di `servizi.file`: i servizi del modulo sono unità di systemd del server (da 1 a 6, per esempio `programma.service`, `programma.path`), per un programma che vive sul server con un installatore suo. Servono `servizi.prepara` (installa, o porta alla versione da installare, e accende) e `servizi.togli` (toglie tutto quando il modulo si disinstalla, e dice che cosa lascia). Lo stack le accende e le tiene accese dopo un riavvio (`systemctl enable --now`), le spegne apposta (`disable --now`), le riavvia e ne mostra il registro (`journalctl`); controlla che dopo l'installazione siano accese. Se il passaggio a una versione nuova non riesce, rilancia `servizi.prepara` con la versione di prima. Niente `servizi.file` e niente `accesso_protetto` insieme a `sistema`. Primo modulo così: la rete radio (mesh2tak) |
| scheda | `servizi.togli` con `servizi.file` (formato 18) | Il file che il motore lancia quando si disinstalla il modulo, **prima** di togliere i contenitori: toglie quello che il modulo ha messo fuori da loro (l'Hub di ICARO: il suo collegamento al login). Se esce con un codice diverso da 0 non si toglie niente e il modulo resta installato e acceso: si può riprovare. Con `servizi.sistema` c'era già dal formato 8, ed è obbligatorio |
| scheda | `servizi.chiede` (formato 4) | Le domande che la console fa all'amministratore **quando preme "Installa"**, prima di installare. Stessa forma dei campi di un pulsante, ma solo dei tipi `testo`, `nome` e `paese` (dal formato 18 anche `email`: `testo` non accetta la chiocciola, perché finisce anche nei certificati): le risposte restano scritte. Senza tutte le risposte il modulo non si installa. I file del modulo le ricevono nelle variabili `TAKIT_RISPOSTA_<ID>` (maiuscolo, i trattini diventano `_`). Si possono cambiare dalla console: che cosa fare dopo lo decide il modulo, con i suoi pulsanti |
| scheda | `versione` | `variabile` (il nome usato nel file dei servizi per la versione), `provata` (la versione provata con questo stack) e `novita` (dove guardare se ne esce una nuova: per ora `github`, un progetto, e `togli`, un prefisso da togliere al nome del rilascio; dal formato 14 anche `passo`, da 1 a 3: quanti numeri fanno la versione principale di un programma che si aggiorna una principale alla volta, come Authentik con `2`. Con `passo` lo stack propone l'ultima correzione della principale subito dopo quella in uso, non la versione più alta; dal formato 18, al posto di `github`, `registro` e `accesso`: vedi sotto). I file `prepara` e `dopo` del modulo ricevono la versione da installare in una variabile con quel nome. Passare a una versione nuova è una scelta dell'amministratore (un pulsante), e passa dagli stessi due file di un'installazione: è lì che un modulo costruito sul server scarica e costruisce la versione nuova. Se il file `prepara` non riesce non viene acceso nulla e resta la versione di prima |
| scheda | `pacchetto` | Un file che l'amministratore carica dalla console: `nome`, `descrizione`, `prefisso` ed `estensione` del nome del file, `massimo_mb`, e `dentro` (le cartelle che deve contenere) |
| scheda | `segreti_forniti` | Tra i `segreti`, quelli che deve dare l'amministratore. Gli altri li crea il motore |

Un modulo senza queste voci resta valido: semplicemente non viene misurato, i suoi dati risultano mancanti
nelle copie, e il motore non lo accende. Sono tre cose che si vedono, non tre errori nascosti.

Regole per i file dei servizi: i nomi dei servizi iniziano con il nome del modulo; le cartelle si scrivono con
`${TAKIT_DATI}/<modulo>/...`; le porte si aprono solo su `127.0.0.1`, tranne quelle dichiarate pubbliche in
`indirizzi`; i segreti si leggono con `${NOME:?}`.

### Voci libere e voci sconosciute

- Una voce che inizia con `x-` è del modulo: lo stack non la legge e non la segnala. Serve per appunti o per
  dati che usa solo il modulo.
- Qualunque altra voce che il formato non conosce viene ignorata e segnalata tra le cose "da guardare". Non è un
  errore, ma così un errore di battitura si vede.

## Le interfacce

L'elenco è in `moduli/interfacce.json`. Ogni voce ha `id`, `nome`, `descrizione` ed eventualmente
`"esterna": true` se la fornisce un servizio fuori dallo stack, e `"usata_da_fuori": true` se la usano programmi fuori
dallo stack (i telefoni che si arruolano, gli altri server TAK federati): per quelle il controllo non dice "nessun modulo
la usa ancora".

## I profili

Un profilo (`profili/<nome>.json`) è l'elenco dei moduli accesi su una macchina.

| Voce | Cosa contiene |
|---|---|
| `formato` | `1` |
| `id` | Il nome del profilo, uguale al nome del file |
| `nome`, `descrizione` | Per chi legge |
| `stato` | `bozza`, `previsto`, `in-lavorazione`, `pronto` |
| `moduli` | I moduli del profilo |
| `aggiuntivi` | Facoltativa (dal 19/11/2026). Quali dei moduli del profilo sono **aggiuntivi**: funzioni in più, che si installano solo su richiesta e si possono disinstallare. Tutti gli altri sono **necessari** |
| `esterni` | I servizi esterni su cui il profilo può contare |
| `estende` | Facoltativa. Il nome di un altro profilo: questo ne prende tutti i moduli e i servizi esterni e aggiunge i propri |
| `domande_aperte` | Facoltativa. Quello che non è ancora deciso |

Con `estende` si aggiunge un modulo a un profilo esistente senza modificarlo. Il profilo che estende prende
anche gli aggiuntivi dell'altro; un modulo portato da un'estensione di norma va tra gli `aggiuntivi`.

### Le tre famiglie di moduli

La console divide i moduli di un server in tre famiglie (`impianto.classe_del_modulo`):

| Famiglia | Chi ne fa parte | Che cosa vuol dire |
|---|---|---|
| `sistema` | I moduli scritti in questo repository (`origine.uso` = `interno`) che non hanno `servizi`, se il profilo non li mette tra gli aggiuntivi | Fanno parte dello stack: ci sono sempre, non si installano e non si tolgono |
| `necessario` | Gli altri moduli del profilo che non sono tra gli `aggiuntivi` | Servono perché il sistema funzioni: si installano con la prima installazione, si spengono ma non si tolgono |
| `aggiuntivo` | Quelli elencati in `aggiuntivi` | Si aggiungono su richiesta e si tolgono; i loro dati restano sul server |

Regole controllate da `controlla.py`: un aggiuntivo deve essere tra i `moduli` del profilo; un modulo
necessario non può richiedere un modulo aggiuntivo né usare un'interfaccia che offre solo un aggiuntivo (se
gli basta quando c'è, la mette in `usa_se_presente`); dei pezzi dello stack possono essere aggiuntivi solo
quelli di cui si può fare a meno, `posta` e `copie` (`controlla.SI_PUO_FARE_SENZA`). Questi non si installano:
sono "in uso" quando il file dell'impianto ha la loro voce (`impianto.in_uso`), e nella loro scheda i pulsanti
con `id` `attiva` e `disattiva` sono riservati: la console mostra il primo solo quando il pezzo non è in uso,
il secondo solo quando lo è. La voce non cambia il formato del profilo: una
versione più vecchia dello stack la segnala tra le cose da guardare e va avanti.

Il modulo `sistema` (fino al 19/11/2026 si chiamava `console`) è la scheda della console stessa: porta i
pulsanti che riguardano il server e lo stack interi e dichiara l'indirizzo `admin`. Quello che riguarda un
solo modulo sta nella scheda di quel modulo.

## Le estensioni

Un'estensione è una cartella fatta come questo repository, che vive altrove:

```
mia-estensione/
  moduli/
    interfacce.json        facoltativo: le interfacce che l'estensione aggiunge
    <nome>/modulo.json     i moduli dell'estensione
  profili/
    <nome>.json            facoltativo: i profili dell'estensione
```

Regole:

- un'estensione può **aggiungere** moduli, interfacce e profili;
- non può **ridefinire** un modulo, un'interfaccia o un profilo che esiste già (né di takit-stack né di un'altra
  estensione): è un errore;
- i suoi moduli possono richiedere moduli e usare interfacce dello stack. Lo stack invece non dipende mai da
  un'estensione: deve passare il controllo anche da solo;
- negli errori, quello che viene da un'estensione è segnato con il suo nome tra parentesi quadre.

Un esempio completo è in [`esempi/estensione-di-esempio`](../esempi/estensione-di-esempio/).

## Gli strumenti

| Comando | Cosa fa |
|---|---|
| `python3 strumenti/controlla.py` | Controlla schede, interfacce e profili |
| `python3 strumenti/controlla.py --estensione CARTELLA` | Controlla lo stack insieme a un'estensione (si può ripetere) |
| `python3 strumenti/controlla.py --scrivi-quadro` | Riscrive `docs/quadro.md` |
| `python3 strumenti/piano.py PROFILO` | Dice che cosa comporta accendere un profilo |
| `python3 strumenti/nuovo_modulo.py NOME --nome "..."` | Crea la scheda di un modulo nuovo |

## Cosa viene controllato

Su ogni scheda:
- ci sono tutte le voci, del tipo giusto, con valori ammessi;
- `id` uguale al nome della cartella;
- le interfacce nominate esistono; nessun modulo offre un'interfaccia esterna;
- porte tra 1 e 65535, sottodomini scritti bene;
- in `segreti` ci sono solo nomi in maiuscolo: un valore viene rifiutato;
- ogni dato dice cosa si perde senza.

Su tutti i moduli insieme:
- i moduli richiesti esistono e non ci sono dipendenze in giro (A richiede B che richiede A);
- ogni interfaccia usata è offerta da qualcuno;
- nessun modulo, interfaccia o profilo è scritto due volte.

Su ogni profilo, contando anche quello che estende:
- i moduli esistono, e ognuno trova nel profilo quelli che richiede;
- ogni interfaccia usata è offerta da un modulo **del profilo**;
- i servizi esterni usati sono tra quelli che il profilo prevede;
- nessun sottodominio e nessuna porta sono usati due volte;
- il profilo esteso esiste, e i profili non si estendono in giro.

Segnala senza fermarsi (sezione "Da guardare" del quadro): licenze non verificate, moduli fuori da ogni profilo,
interfacce che nessuno usa ancora, voci sconosciute.

### Le prove del collaudo e il file che resta (formato 15)

- **`"collaudo": true`** su un pulsante dice che quel pulsante è una prova del modulo: il collaudo del server
  (pagina Sistema) lo preme da solo, in fila con quelli degli altri moduli in uso. Vale solo per un pulsante che non
  chiede niente e non cambia niente di importante: con `collaudo` non si possono scrivere `chiede`, `conferma`,
  `consegna` o `riceve`. Il file riceve `TAKIT_COLLAUDO=1`. Passa se esce con 0; le righe con `!` del suo "In breve"
  finiscono tra le cose da guardare, la prima riga con `ERRORE` dice perché non è passata.
- **`"sempre": true`** in `consegna` lascia scaricare il file anche quando il pulsante esce con un codice diverso
  da 0, se il file è stato scritto. Senza, vale la regola di prima: file solo se il pulsante riesce.

### Versioni da un registro privato di immagini (formato 18)

Per un programma che il suo autore distribuisce come immagini già pronte in un registro privato (come `ghcr.io`), e
non come rilasci pubblici su GitHub. Dentro `versione.novita`, al posto di `github` e `togli`:

- **`"registro": "ghcr.io/proprietario/nome"`**: un'immagine del registro. Le versioni sono le sue etichette fatte di
  tre numeri (`0.3.0`); `latest` e le altre non contano. Se il programma ha più immagini che escono insieme, basta
  nominarne una;
- **`"accesso": ["NOME_UTENTE", "NOME_TOKEN"]`**: i nomi di due segreti del modulo (di solito tra i `segreti_forniti`,
  dati dall'amministratore con un pulsante del modulo) con il nome utente e un token di sola lettura.

Il controllo degli aggiornamenti legge le etichette con quell'accesso (`strumenti/registri.py`; il token non compare
mai e non segue un rinvio verso un altro indirizzo) e annuncia la versione più alta, come per GitHub. Il registro non
dice quando è uscita ogni versione: un'installazione nuova parte da `provata`, non dall'ultima rimasta senza
correzioni per tre giorni. Senza `versione.prova` una versione più nuova di `provata` si annuncia ma non si installa
finché i manutentori dello stack non alzano `provata`. Le prove guardano un registro finto: `TAKIT_REGISTRO_DI_PROVA` (un
indirizzo `http://127.0.0.1:<porta>`) vale al posto di ogni registro vero. Primo modulo così: l'Hub di ICARO.

Con `versione.prova` le versioni nuove si verificano da sole, come per gli altri moduli (dal 13/12/2026 l'Hub di ICARO:
`"minuti": 3`, `"a_fondo": {"memoria_mb": 2048, "minuti": 45, "di_notte": true}`). Per il controllo leggero
`registri.descrizione()` legge com'è fatta un'etichetta senza scaricarla (pochi KB: l'indice, il manifesto per il
processore del server, la configurazione con le etichette dell'immagine) e l'impronta che Docker annoterà dopo averla
scaricata. La prova a fondo scarica le immagini, le avvia su una copia e, se passa, lascia al modulo quello che serve
perché il file `prepara` installi la versione (per l'Hub: `versioni-compatibili.txt`, con le impronte).

### Altri pulsanti "Apri" (formato 18)

Dentro `pagina`, con `sottodominio`, **`"altre": [{"nome": "Apri la gestione", "percorso": "/gestione.html"}]`** (da 1 a 4
voci) aggiunge nella console altri pulsanti "Apri", verso percorsi dello stesso indirizzo: per un programma che ha una
sua pagina di gestione. Si aprono in una pagina nuova del browser; chi può entrarci lo decide il programma (o
l'accesso scritto in `indirizzi`), non la console.

### La pagina dove si chiede un account (formato 16)

Su un indirizzo di tipo `sottodominio` con accesso `login`, **`"registrazione": "/percorso"`** dice che a quel
percorso chi non ha ancora un account lo chiede. Il percorso inizia con `/` e deve essere tra gli `aperti` (preciso,
o coperto da uno che finisce con `*`). Con quel modulo installato, la pagina del login mostra il collegamento
"Hai bisogno di un account? Registrati." che porta li' (file `login/takit-registrazione.yaml`, scritto dal motore);
senza, il collegamento non c'e'. In un profilo la puo' avere una pagina sola. Oggi: il portale, `/request-access`.

### Le scorciatoie sul telefono (formato 19)

Un pulsante può avere **`"scorciatoia": {"nome": "Nuovo certificato", "sotto": "per un programma"}`**: un nome corto
(al massimo 22 caratteri) e una riga sotto (al massimo 24) che dice per che cosa è. Sul telefono la pagina del modulo
mette in cima, in tessere su due colonne, i pulsanti che hanno una scorciatoia, nell'ordine della scheda; gli altri
stanno sotto "Altre azioni". Al massimo quattro per modulo: sono i pulsanti che si usano di più, non i più importanti.
Non vanno date a un pulsante che fa qualcosa di pesante senza chiedere conferma (in una tessera si preme facilmente).
Sul computer non cambia niente. Se due pulsanti si vedono uno alla volta (della sorveglianza "Sospendi gli avvisi" e
"Riattiva gli avvisi"), contano tutti e due. Oggi: TAK Server, Backup, Sistema e Sorveglianza.

### I percorsi di una pagina serviti da un altro modulo (formato 20)

Su un indirizzo di tipo `sottodominio` con accesso `pubblico` (una pagina che ha il suo login) e la sua `porta_locale`,
**`"percorsi": [{"percorso": "/video/hls/*", "modulo": "video", "porta": 19600, "permesso": "/api/droni/accesso", "argomento": "flusso"}]`** (da 1 a 8
voci) manda quel percorso alla porta di un altro modulo, se è installato. Prima di **ogni** richiesta l'ingresso chiede
alla pagina, al percorso `permesso` e con il cookie di chi arriva, se la persona può: passa solo con una risposta 2xx.
La domanda dice anche quale flusso: per `/video/hls/live/drone1/index.m3u8` chiede `/api/droni/accesso?flusso=live/drone1`.
Il flusso sono sempre due pezzi, seguiti da un file; un indirizzo scritto in un altro modo riceve 404.
Una risposta diversa, una pagina spenta o che non conosce quella domanda tengono chiuso. All'altro modulo arrivano gli
indirizzi senza il prefisso, e non arrivano né il cookie né credenziali. Lo dichiara la scheda della pagina, non quella
dell'altro modulo: nessuno può aggiungere percorsi alla pagina di un altro. Oggi: i video dei droni sotto ICARO.

Chi usa questa voce deve controllare che al percorso `permesso` la pagina risponda davvero 401 o 403 a chi non è entrato
(per i video: `moduli/video/servizi/guardia.sh`).

### I canali scelti da un elenco, e ricordati (formato 17)

Nei campi `canali` (di qualunque formato) la console propone i canali che esistono: una casella per ognuno, più una
riga per scriverne uno che nell'elenco non c'è. I canali che esistono sono i gruppi del login che iniziano con
`tak_` (li crea TAK Portal), senza quelli dei ruoli (`tak_ROLE_...`): li rilegge il giro di guardia, ogni cinque
minuti (`strumenti/canali.py`). Se non si sanno (login spento, elenco più vecchio di mezz'ora) il campo torna una
riga da scrivere. Al file del pulsante arriva sempre la stessa riga: i canali separati da una virgola.

Dal formato 17 un campo `canali` di un pulsante può dire **`"ricorda": true`**: la console mette da parte la
risposta dell'ultima volta in cui il pulsante è riuscito e la ripropone già segnata. Va bene per i pulsanti che
dicono in quali canali sta **una** cosa, dove ripremere vuol dire cambiarli (il certificato della rete radio). Non
per quelli che ogni volta parlano di una cosa diversa (un altro server federato). Oggi: `rete-radio`,
"Certificato per i gateway in ascolto".

## Cosa arriverà nei prossimi formati

Si aggiunge quando serve davvero. Le schede dei formati di oggi resteranno valide.

- **Pulsanti che fanno scegliere da un elenco e pulsanti che mostrano codici una volta sola**: arrivano con i
  moduli che ne hanno bisogno (tappa 3). I campi da riempire e i file da scaricare ci sono dal formato 4.
- **`utenti`**: cosa fare quando un utente viene creato o tolto (tappa 3).
