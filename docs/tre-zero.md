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

1. **Laboratorio automatico, senza macchine in più.** Deciso con Andrea il 2/12/2026: niente server a noleggio e
   nessun costo fisso. La prova gira sulle macchine di GitHub, le stesse delle prove di ogni pubblicazione:
   installazione da zero, collaudo, "Rimetti un backup", poi la macchina sparisce.
   - **Quando gira**: a richiesta e prima di ogni versione da mettere in laboratorio, non a ogni modifica. Dal 16/11
     al 2/12/2026 le prove normali hanno usato circa 580 minuti (130 giri); il piano gratuito ne dà 2.000 al mese
     per un repository privato. Una prova completa è stimata in mezz'ora: una ventina al mese ci stanno, cinquanta no.
   - **La macchina**: 2 processori, 8 GB di memoria, 14 GB di disco (repository privato). La memoria è quella del
     laboratorio; il disco è da provare (sul laboratorio lo stack con backup e immagini vecchie occupa 50 GB).
   - **Che cosa non può provare** (resta sul laboratorio, a mano): certificato pubblico e arruolamento con un
     telefono, spegnimento brusco e riavvio, allarme da fuori. Serve quindi un modo di installare lo stack senza nome
     pubblico, con certificati interni: è il primo pezzo di codice da scrivere.
   - **Il pacchetto del TAK Server**: non nel repository. In un deposito privato su Cloudflare R2 (la parte gratuita
     copre 10 GB), letto con una chiave di sola lettura che Andrea mette nei segreti di GitHub; mai in una
     conversazione.
   - **Nessun addebito a sorpresa**: senza un metodo di pagamento sul conto GitHub, finiti i minuti le prove si
     fermano fino al mese dopo; con un metodo di pagamento va tenuto un tetto di spesa a zero. Da far controllare ad
     Andrea prima di cominciare.
   **Stato al 2/12/2026: il primo pezzo gira** (tre giri riusciti su GitHub, l'ultimo 46868734350). Su una macchina
   che nasce e sparisce, in cinque minuti e senza nessuno davanti: `installa.sh` senza domande, ingresso con
   certificati interni (voce `certificati` dell'impianto), login unico, backup attivato fatto e verificato, giro di
   sorveglianza senza errori, collaudo passato ("6 moduli rispondono, 5 prove passate su 5"), rapporto. I pulsanti
   si premono con `strumenti/premi.py`, che passa dalla coda della console come la pagina. Misurato: 2 processori,
   7,8 GB di memoria; disco con 16 GB liberi all'arrivo e 41 dopo aver tolto programmi che lo stack non usa;
   installare il login dura tre minuti. **Manca**: TAK Server e portale (aspettano il pacchetto in un deposito
   privato) e la prova dopo un aggiornamento dello stack.

   Il messaggio del commit decide che cosa gira su questo ramo: senza segni, le prove normali; con `[laboratorio]`
   anche la prova di installazione; con `[solo-laboratorio]` soltanto quella. I due segni contano anche se scritti
   nel corpo del messaggio.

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
