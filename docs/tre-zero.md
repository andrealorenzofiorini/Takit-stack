# takit-stack 3.0: il piano e le regole del ramo

Scritto il 2/12/2026. Questo file vive sul ramo `tre-zero`.

## In una frase

Lo stesso stack che si installa e si prova da solo, su server fisso o in valigetta, con la radio dentro.
Meno pezzi nuovi, più solidità.

## Condizione

La 3.0 non prende il posto della 2.0 finché la 2.0 non regge il server vero, con utenti veri, per qualche mese.
Fino ad allora qui si prepara soltanto.

## Regole del ramo

- **`main` è la 2.0.** Il laboratorio e ogni server installato seguono `main` ("Aggiorna lo stack" guarda il ramo da
  cui è stato installato). Su `main` vanno solo le correzioni della 2.0.
- **`tre-zero` è la 3.0.** Nessun server lo segue. Ci si lavora senza toccare il conto della settimana senza
  correzioni.
- Ogni correzione fatta su `main` si porta qui con `git merge main`, spesso: più i due rami si allontanano, più
  costa riunirli.
- Da `tre-zero` a `main` non passa niente finché la condizione qui sopra non è vera. Quando passa, passa un lavoro
  alla volta, ciascuno provato.
- I controlli automatici di GitHub girano anche su questo ramo: devono restare verdi.
- Il ramo `tre-zero` **non si installa sul laboratorio**. Si prova su macchine sue (vedi il lavoro 1).

## I lavori, in ordine di valore

1. **Laboratorio automatico.** A ogni versione una macchina usa-e-getta: installazione da zero, collaudo, "Rimetti
   un backup", cancellazione. Oggi lo fa una persona premendo pulsanti. Da decidere prima: dove tenere il pacchetto
   del TAK Server (non può stare nel repository), chi paga le macchine di prova, dove stanno le chiavi (nei segreti di
   GitHub, messe da chi amministra, mai in una conversazione).
2. **Un file solo, due forme.** Server fisso e valigetta: progetto in `claude/takit-nodo-da-campo-progetto.md` (nei
   documenti del progetto). Tutto quello che oggi pretende internet deve saper aspettare.
3. **La radio dentro lo stack.** Conversione nel server come strada principale (deciso il 2/12/2026), gateway senza
   certificato TAK, nei due sensi. APRS e le altre fonti con lo stesso schema.
4. **Non dipendere da una persona sola.** Secondo amministratore con permessi ridotti, aggiornamenti che si regolano
   da soli, "cosa fare se" dentro la console, ripristino provato su un server diverso (mai fatto).
5. **Sicurezza da server vero.** Firewall sulle porte TAK, cambio dell'autorità intermedia (quella del server in
   funzione scade nel 2028), revoca dei certificati dalla console.
6. **Meno toppe nostre attorno al TAK Server.** Segnalare a chi lo sviluppa i due difetti trovati il 26-27/11/2026
   (il contenitore del database che non si ferma con garbo; l'archivio del diario che fallisce): se li correggono,
   `servizi/avvio-db.sh` e `sistema_il_diario` si possono togliere.

## Da non fare

- Un client con mappa nostro: per chi usa il sistema c'è ICARO, da integrare.
- Voce/PTT, Reticulum.
- Il catalogo di infra-TAK (MDM, WebODM, simulatore) senza un uso reale: ogni modulo in più lo mantiene una persona
  sola.
