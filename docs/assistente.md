# Connettore per Claude (modulo Assistente)

Il modulo **Assistente** permette a Claude di leggere lo stato del server per conto di un amministratore, senza
copiare comandi o allegare rapporti. Claude può:

- leggere lo stato che mostra la console: moduli, versioni, aggiornamenti disponibili, avvisi;
- leggere l'ultimo controllo della sorveglianza e le ultime operazioni della console, con il testo completo del
  risultato;
- leggere memoria, carico e disco del server;
- eseguire i pulsanti **di sola lettura** elencati in `moduli/assistente/pulsanti.json` (i controlli dei moduli, il
  rapporto per l'assistenza, l'elenco dei backup, le scadenze dei certificati…). Il rapporto per l'assistenza arriva
  intero a Claude, con i registri dei moduli.

Non può modificare nulla: non installa, non riavvia, non cambia utenti né certificati. Questo limite è scritto in due
punti: il connettore conosce solo quei pulsanti, e la console, da amministratore del server, ricontrolla ogni
richiesta contro lo stesso elenco e rifiuta un pulsante che chiede dati, un file o una conferma.

## Che cosa serve

- Un server con indirizzo pubblico e certificato pubblico (Let's Encrypt): Claude si collega da internet.
- Il nome `mcp.<dominio>` nel DNS, che punta al server, come gli altri nomi dello stack.
- Un utente amministratore dello stack (gruppo "authentik Admins" del login) con il codice dal telefono configurato.
- Un account Claude in cui si possono aggiungere connettori personalizzati (Impostazioni → Connettori).

## Installazione

1. Nel DNS, aggiungere il nome `mcp.<dominio>` verso l'indirizzo del server (come `admin.<dominio>`).
2. Aprire la console, pagina **Moduli**, modulo **Assistente (connettore per Claude)**, premere **Installa**.
   L'installazione crea un utente di sistema senza privilegi, collega il connettore al login unico e avvia il servizio.
   Nessun altro modulo si riavvia, tranne l'ingresso per qualche secondo.
3. Nella stessa pagina premere **Controlla il connettore**. Deve comparire "✔ Connettore funzionante".

## Collegare Claude

1. In Claude aprire **Impostazioni → Connettori** e premere **Aggiungi connettore personalizzato**.
2. Nome: per esempio `takit lab`. URL: `https://mcp.<dominio>/mcp`. Lasciare vuoti identificativo e segreto
   (sezione avanzata): Claude si registra da solo.
3. Premere **Aggiungi**, poi **Connetti**. Si apre la pagina del login unico: entrare con l'utente amministratore e il
   codice dal telefono.
4. Il connettore mostra una pagina di conferma con il nome dell'utente e il programma che si collega. Premere
   **Consenti**. Il browser torna a Claude e il connettore risulta collegato.
5. In una conversazione, attivare il connettore e chiedere per esempio "Com'è lo stato del server?".

Claude Code si collega allo stesso modo: `claude mcp add --transport http takit https://mcp.<dominio>/mcp`, poi
`/mcp` per entrare. La pagina di conferma avvisa che il ritorno è un indirizzo locale.

## Sicurezza

- **Chi entra**: solo gli amministratori dello stack, dal login unico con il codice dal telefono. Il login stesso
  rifiuta gli altri utenti, e il connettore controlla di nuovo il gruppo.
- **Quanto dura**: Claude riceve un gettone valido un'ora. Ogni rinnovo ripassa dal login: un utente rimosso dal
  gruppo degli amministratori o disattivato perde l'accesso entro un'ora. Senza uso, il collegamento scade dopo 30
  giorni. Un gettone di rinnovo usato due volte (copiato da qualcuno) chiude tutto il collegamento.
- **Che cosa resta sul server**: solo le impronte dei gettoni, mai i gettoni. Il registro delle richieste si vede
  con **Mostra collegamenti e registro**; le operazioni eseguite da Claude compaiono tra le operazioni della console
  con il nome dell'amministratore preceduto da `claude.`.
- **Revoca**: **Scollega Claude** revoca subito tutti i collegamenti. Disinstallando il modulo si rimuovono anche il
  fornitore nel login, l'utente di sistema e tutti i dati del connettore.
- **Dove vanno i dati**: quello che Claude legge viene inviato ad Anthropic per la risposta. Comprende nomi utente,
  indirizzi IP, nomi dei moduli e dei server federati, righe dei registri. Le posizioni dei volontari non sono tra i
  dati letti (il connettore non legge il database del TAK Server né la rete radio). Se l'organizzazione ha regole sul
  trattamento dei dati, verificarle prima di installare il modulo su un server in uso.
- **Sul server**: il servizio gira come `takit-assistente`, senza privilegi, con il file system in sola lettura tranne
  la sua cartella e quella delle richieste; non legge i segreti dello stack e non usa Docker. I pulsanti li esegue la
  console, come quelli premuti dalla pagina, al massimo 30 all'ora.

## Come funziona

```
Claude ──https──> ingresso (mcp.<dominio>) ──> takit-assistente (127.0.0.1:19580, utente senza privilegi)
                                                 │  legge: <lavoro>/pubblico/stato.json, esiti, salute.json
                                                 │  scrive: <lavoro>/assistente/richieste/<id>.json
                                                 ▼
                         takit-assistente-richieste.path ──> takit_console.py assistente (amministratore)
                                                 │  ricontrolla contro moduli/assistente/pulsanti.json
                                                 ▼
                                   coda della console ──> pulsante ──> esito (+ file in assistente/consegne)
```

L'autorizzazione segue le regole dei connettori di Claude: risposta 401 con il puntatore ai metadati, registrazione
dinamica (solo per gli indirizzi di ritorno di Claude), PKCE S256, rinnovo con rotazione. Il connettore rimanda al
login unico con un suo fornitore OpenID riservato e dà a Claude gettoni suoi: i gettoni del login non escono dal
server.

## Aggiungere un pulsante all'elenco

Solo pulsanti che leggono: si aggiunge una riga a `moduli/assistente/pulsanti.json`. Le prove
(`prove/prova_assistente.py`) verificano che ogni pulsante dell'elenco esista, non chieda dati, file o conferme e
dichiari nella descrizione che non modifica nulla.
