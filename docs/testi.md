# Come si scrivono i testi dello stack

Regole per tutto quello che leggono gli amministratori: la pagina della console, le schede dei moduli (nomi e
descrizioni dei pulsanti, conferme, domande), i controlli della sorveglianza, le email, i messaggi di errore. Decise il
13/12/2026 (richiesta: "la parte scritta di tutto lo stack dovrebbe essere un po' più professionale"). Chi aggiunge un
testo nuovo lo scrive così; `prove/prova_testi.py` controlla le forme più comuni da evitare e, dal 14/12/2026, che
nessun messaggio citi un pulsante con il nome che aveva prima del 13/12/2026.

## Registro

- **Niente "tu" e niente "Lei".** Si scrive in forma impersonale ("si", passivo) o con il soggetto che fa l'azione:
  "Il server si riavvia tra un minuto", "I dati restano sul server".
- **Le istruzioni all'amministratore usano l'infinito**: "Aprire la pagina del modulo e premere «Installa»",
  "Verificare la connessione e riprovare". Non "Apri…", "Premi…", "Fallo quando…".
- **La console e lo stack non parlano in prima persona**: "Impossibile leggere il risultato", non "Non riesco a
  leggere il risultato"; "Lettura delle schede…", non "Leggo le schede…".
- **Niente modi di dire, metafore, diminutivi, punti esclamativi.** "Tutto a posto" → "Tutti i servizi funzionano";
  "da guardare" → "da verificare"; "sotto sforzo" → "sovraccarico"; "giro di controlli" → "controllo".
- **Parole semplici, non gergo.** Professionale non vuol dire tecnico: chi legge non è un informatico. Un termine
  tecnico (DNS, certificato, porta) si usa quando non ce n'è uno più semplice, e la descrizione dice a che cosa serve.

## Forme

| Dove | Come | Esempio |
|---|---|---|
| Titolo di un avviso, di una cosa da fare, di un controllo | Etichetta di stato: nome + condizione, senza punto finale | "Allarme esterno non configurato", "Riavvio del server necessario" |
| Pulsante | Verbo all'imperativo + oggetto: è la forma usata da tutti i programmi, non è un "tu" | "Riavvia il server", "Segna come letto" |
| Descrizione di un pulsante | Che cosa fa, in terza persona; poi che cosa si ferma e quanto dura; poi quando usarlo | "Scarica l'ultima versione e riavvia la console. Non modifica dati e password." |
| Conferma | Domanda all'infinito + conseguenze + quando farlo | "Riavviare il server? Per tre-cinque minuti… Da eseguire quando non ci sono interventi in corso." |
| Errore | "Impossibile …" o "… non riuscito", poi il motivo, poi che cosa fare all'infinito | "Caricamento interrotto: verificare la connessione e riprovare." |
| Stato dopo un'azione | Lo stesso verbo del pulsante | "Segna come letto" → "Letto da …" |

Un'azione ha lo stesso nome dappertutto: nel pulsante, nelle descrizioni che lo citano, nei documenti.

## Risultati delle operazioni

Quello che un pulsante scrive mentre lavora e alla fine (dal 13/12/2026, seconda parte della revisione):

- **Le righe di avanzamento descrivono l'operazione con un sostantivo**: "download delle immagini…", "attesa della
  risposta…", "rimozione della copia di prova…", non "scarico…", "aspetto…", "tolgo…".
- **La riga "== In breve" chiude il risultato** e la prima riga dopo comincia con ✔, ! oppure ERRORE: è quella che
  la console mostra senza aprire i dettagli.
- **Un'operazione che si ferma senza modificare nulla lo dice**: "Nessuna modifica." (oppure "Nessuna modifica:
  restano le impostazioni precedenti.").
- **Gli errori seguono la forma della tabella**: "Impossibile …" o "… non riuscito", il motivo, poi che cosa fare
  all'infinito ("Riprovare tra qualche minuto", "Preparare un rapporto per l'assistenza").

## Eccezioni

- **I file `moduli/<id>/servizi/` non si modificano per i soli testi**: un cambiamento lì fa ripetere l'installazione
  del modulo dopo l'aggiornamento dello stack (login, portale, TAK Server). Alcuni messaggi lì dentro usano ancora le
  forme precedenti e si allineano quando il file cambia per altri motivi.
- **I testi dei file generati per l'ingresso (Caddy) e per il login (Authentik)**, quelli che vedono i volontari, non
  si modificano per il solo stile: cambiarli fa riscrivere quei file su ogni server. Per questo il login dice ancora
  "takit - codice per chi amministra" (`prove/prova_testi.py`, `NEI_FILE_GENERATI`).
- **Le parole che i programmi riconoscono** (stati, chiavi, intestazioni lette da un altro programma) restano come
  sono, anche se oggi si scriverebbero diversamente.
- **I nomi dei pulsanti citati fuori dalle schede restano**: "Certificato per i gateway in ascolto" (citato da
  mesh2tak), "Torna al pacchetto di prima", "Accesso alle immagini di ICARO" e "Versioni di ICARO pubblicate" (citati
  dai file `servizi/`).

## Parole

| Da evitare | Da usare |
|---|---|
| allarme da fuori | allarme esterno |
| avvisi per posta | avvisi email |
| secondo accesso (alla console) | accesso diretto alla console |
| rimedi automatici | ripristini automatici |
| chi cura lo stack | i manutentori dello stack |
| togliere (un modulo, un dato) | rimuovere; per un modulo, disinstallare |
| accendere, riaccendere, spegnere (una funzione: avvisi, federazione, blocco) | attivare, riattivare, disattivare |
| riaccendere, far ripartire (un servizio, il server) | riavviare. Il pulsante "Spegni" di un modulo resta: ne ferma i servizi |
| rimettere un backup | ripristinare un backup |
| mandare (un'email, un avviso) | inviare |
| fare, premere (un'operazione, da parte dello stack) | eseguire |
| guardare, vedere (il sistema che controlla) | verificare, controllare |
| fare da solo, rifare da solo | automaticamente, ripetere automaticamente |
| il lavoro, la cosa | l'operazione |
| Ho visto | Segna come letto |
| copia di sicurezza, copia (un backup) | backup |
| non ho cambiato nulla, non ho toccato niente | Nessuna modifica |
| a posto | funziona, corretto, aggiornato (secondo il caso) |
| adesso | ora |
| chi amministra (nei messaggi, nelle schede, nella pagina) | gli amministratori |

"Intervento" vuol dire sempre un intervento di soccorso: non si usa per le operazioni sul server.
