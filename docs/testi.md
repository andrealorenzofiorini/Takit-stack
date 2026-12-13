# Come si scrivono i testi dello stack

Regole per tutto quello che legge chi amministra: la pagina della console, le schede dei moduli (nomi e descrizioni
dei pulsanti, conferme, domande), i controlli della sorveglianza, le email, i messaggi di errore. Decise il
13/12/2026 (Andrea: "la parte scritta di tutto lo stack dovrebbe essere un po' più professionale"). Chi aggiunge un
testo nuovo lo scrive così; `prove/prova_testi.py` controlla le forme più comuni da evitare.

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

"Intervento" vuol dire sempre un intervento di soccorso: non si usa per le operazioni sul server.
