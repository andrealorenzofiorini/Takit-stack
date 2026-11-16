# La console

La console è la pagina unica da cui si gestisce lo stack. Non ha un elenco suo di cose da mostrare: legge le
schede dei moduli e costruisce la pagina da lì. Un modulo nuovo, anche aggiunto con un'estensione, compare da
solo con la sua linguetta e i suoi pulsanti.

Viene dalla console di `Takit-admin` (stesso autore, stessa licenza), che resta in servizio sul server di oggi
e non viene toccata. Questa è la versione che legge le schede; per ora gira solo in prova.

## Che cosa si vede

- **Riepilogo**: tutti i moduli del profilo, con il loro stato; le ultime cose fatte; gli errori delle schede.
- **Una linguetta per ogni modulo che ha pulsanti o una pagina sua.** Gli altri si aprono dal Riepilogo.
- Dentro un modulo: descrizione, pulsanti, il collegamento alla sua pagina, la scheda riassunta, il risultato
  dell'ultima operazione.

Il pallino accanto a un modulo è verde se risponde, rosso se non risponde o se l'ultima operazione è fallita,
grigio se la sua scheda non dice come misurarlo. La misura è la stessa della sorveglianza: la fa
`strumenti/salute.py`, leggendo la voce `controllo` di ogni scheda. In cima al Riepilogo c'è il conto.

## Come è fatta

Due programmi, nello stesso file `console/takit_console.py`:

| Comando | Chi è | Che cosa fa |
|---|---|---|
| `servi` | il servizio web, senza privilegi | Mostra la pagina e mette le richieste in una cartella. Non lancia nulla |
| `lavora` | chi esegue, come amministratore | Svuota la cartella, ricontrolla tutto, lancia il file del pulsante |

La pagina non manda mai comandi: manda il nome di un modulo e il nome di un pulsante. Che cosa lanciare lo
decide la scheda, riletta ogni volta da chi lavora.

## Il file dell'impianto

Dice alla console che cosa gira su questo server. Esempio in `console/impianto-esempio.json`.

| Voce | Cosa contiene |
|---|---|
| `formato` | `1` |
| `profilo` | Il profilo di questo server, per esempio `centrale` |
| `dominio` | Facoltativa. Il dominio, per esempio `takit.org`: serve a comporre gli indirizzi delle pagine |
| `estensioni` | Facoltativa. Le cartelle delle estensioni da caricare, scritte per intero |
| `radice` | Facoltativa. Dove sta questo repository. Se manca, è quello da cui gira la console |
| `lavoro` | Facoltativa. Dove la console tiene coda e risultati |
| `porta` | Facoltativa. La porta su cui ascolta il servizio web, solo su 127.0.0.1 |

Nel file non ci sono segreti.

## Che cosa può fare un pulsante, e che cosa no

Un pulsante gira come amministratore del server. Per questo le regole sono strette, e sono controllate due
volte: quando si controllano le schede e di nuovo un attimo prima di lanciare.

- È un file `.sh` che sta dentro la cartella del suo modulo. Niente collegamenti verso altri posti.
- Riceve solo gli argomenti fissi scritti nella scheda. Dalla pagina non arriva nessun testo libero.
- Il file e le sue cartelle non devono poter essere cambiati da altri utenti del server.
- Dell'ambiente di chi lavora non passa nulla: il file riceve solo le variabili `TAKIT_...` (dove sta lo stack,
  quale profilo, quale modulo, chi ha premuto il pulsante).
- Un pulsante alla volta. Dopo 15 minuti viene fermato.
- Se nel testo che stampa compare il valore di un segreto del server, nella pagina viene sostituito con `•••`.
- Se le schede hanno un errore, la console si ferma del tutto e lo dice: non lancia nulla finché non è sistemato.
- Un modulo che non fa parte del profilo del server non si può lanciare.

**Installare un'estensione vuol dire fidarsi di chi l'ha scritta.** I suoi pulsanti girano come amministratore,
come quelli dello stack. Le regole sopra impediscono gli errori e gli abusi dalla pagina, non proteggono da
un'estensione scritta male o in malafede.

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
  console di `Takit-admin` li ha; qui arrivano con i moduli che ne hanno bisogno (certificati, ICARO).
