# Il laboratorio automatico

Una macchina di GitHub che nasce, installa lo stack da zero, lo prova e sparisce. Nessun server in più e nessun costo
fisso (deciso con Andrea il 2/12/2026: sul conto GitHub non c'è un metodo di pagamento, quindi finiti i minuti
gratuiti le prove si fermano e basta).

Sta in `.github/workflows/laboratorio.yml`. I pulsanti si premono con `strumenti/premi.py`, che passa dalla stessa
coda della console e dagli stessi controlli della pagina.

## Che cosa prova

1. `installa.sh` senza domande (`TAKIT_SENZA_DOMANDE=1`), con i **certificati interni** (`"certificati": "interni"`
   nel file dell'impianto): il nome `prova.test` non esiste su internet.
2. "Verifica il collegamento a internet": deve accorgersi che dall'esterno questa macchina non si raggiunge.
3. Ingresso e login unico installati dalla coda della console. Il registro mostra da quale versione sono partiti
   (dal 4/12/2026 l'ultima pubblicata e assestata, chiesta davvero a GitHub, o quella di riserva con il perché).
4. Backup attivato, fatto e verificato; giro di sorveglianza senza errori.
5. "Ripristina un backup": dopo il backup si lascia un segno nel database del login, e dopo il ripristino non deve
   esserci più.
6. Collaudo, che deve passare.
7. **Il modulo Collegamento con un relay finto**: un contenitore sulla stessa macchina, con un suo indirizzo e SSH
   acceso, come una macchina in affitto. Lo stack ci entra con la sua chiave, lo prepara, apre il tunnel; poi prova le
   porte passando dal relay e chiede la pagina dell'ingresso al nome risolto sull'indirizzo del relay. Tunnel vero e
   inoltro vero; quello che non c'è è internet in mezzo. Poi al relay si tolgono le regole: la prova delle porte
   deve dire rosso, e "Aggiorna il relay" deve rimetterle senza cambiare le chiavi e senza spegnere il tunnel.
8. **"Aggiorna tutto"** (dal 4/12/2026) con una versione finta dello stack che cambia il file dei servizi
   dell'ingresso: backup, stack, installazione dell'ingresso rifatta da sola, controllo delle versioni nuove, moduli
   (se nel mondo è uscito qualcosa di compatibile si aggiornano davvero), collaudo. Il riepilogo deve avere tutte le
   righe e finire senza errori.
9. "Scollega il relay"; rapporto per l'assistenza, stampato nel registro.
10. **La posta del login** (dal 5/12/2026, `2.2.0`): un fornitore di posta finto (Mailpit, che tiene le email e le fa
    leggere) con un certificato firmato da un'autorità finta, di cui la macchina si fida. "Configura la posta" dal
    pulsante vero; la console deve rifare da sola l'installazione del login, e il login deve dire che non riconosce
    chi ha firmato il certificato (Authentik lo controlla davvero) e mostrare "Password dimenticata?". Poi i suoi
    contenitori si fidano dell'autorità finta: "Invia un'email di prova dal login" deve consegnare, e
    `prove/recupero_password.py` percorre "Password dimenticata?" come una persona (email in italiano, "Continua",
    collegamento che vale una volta, password debole rifiutata, password nuova scritta, utente disattivato che resta
    disattivato, nome che non c'è senza email). Alla fine: nel rapporto non c'è la chiave della posta.
11. **Il codice per chi amministra e il limite alle password sbagliate** (dal 7/12/2026, `2.3.0`):
    `prove/secondo_fattore.py` entra dalla pagina del login come una persona, legge il segreto dal QR e calcola i
    codici come l'app del telefono. akadmin deve configurare il codice, poi entra solo con il codice giusto; un utente
    che non amministra entra con la sola password, e dopo cinque password sbagliate il login si ferma per lui (per
    akadmin no). Poi i pulsanti: "Rimuovi il codice di un utente" (akadmin ne riconfigura uno), "Disattiva il codice per gli
    amministratori" (akadmin entra con la sola password), "Riattiva il codice per gli amministratori" (il codice torna
    obbligatorio).
12. **L'elenco risponde dalla sua memoria, e Authentik 2026.11** (dal 9/12/2026, `2.3.1`): "Controlla l'elenco di utenti e gruppi" deve
    dire che l'elenco risponde dalla memoria con il tempo misurato di un controllo rifatto, e nel registro
    dell'elenco non deve esserci "skipping bind cache". Verso la fine il login, partito dalla 2026.8, sale alla
    2026.11 per la strada di chi amministra ("Prova la versione nuova su una copia", poi "Aggiorna alla versione
    nuova"): la prova sulla copia deve misurare la memoria, e dopo l'aggiornamento l'elenco deve rispondere ancora
    dalla memoria. Poi, sulla 2026.11, di nuovo il codice per chi amministra e il limite alle password sbagliate.
13. **I canali da scegliere** (dal 9/12/2026, `2.4.0`): `prove/canali_dal_login.py` crea nel login vero tre gruppi
    (un canale, un ruolo, uno che non c'entra), fa quello che fa il giro di guardia e controlla che nello stato
    della console ci sia solo il canale, senza `tak_`, e che tolto il gruppo sparisca.

## Che cosa non può provare

Resta sul laboratorio vero (`lab.takit.org`), a mano: certificato pubblico e arruolamento con un telefono,
spegnimento brusco e riavvio, allarme esterno.

Manca ancora: TAK Server e portale (quindi anche la posta del portale). Serve il pacchetto di tak.gov in un deposito privato (non nel repository) e una
chiave di sola lettura nei segreti di GitHub, messa da chi amministra: mai in una conversazione.

## Quando gira

I minuti gratuiti sono 2.000 al mese (repository privato). Dal 4/12/2026 gira sia su `main` sia sul ramo di lavoro;
il messaggio del commit decide:

| Nel messaggio | Che cosa gira | Minuti circa |
|---|---|---|
| niente | le prove normali (`prove.yml`) | 8 |
| `[laboratorio]` | prove normali e laboratorio automatico | 8 + 10 |
| `[solo-laboratorio]` | soltanto il laboratorio automatico | 10 |

I due segni contano anche se scritti nel corpo del messaggio.

## I rami

- `main` è lo stack in uso: lo seguono il laboratorio vero e ogni server installato. Ogni commit su `main` fa
  comparire "c'è una versione nuova" sulle console.
- Il lavoro nuovo si fa su un ramo, che nessun server segue. Le correzioni fatte su `main` si portano sul ramo con
  `git merge main`. Il ramo entra in `main` quando quello che contiene è provato e Andrea lo decide.
- Il ramo `collegamento` (modulo Collegamento, laboratorio automatico, "Aggiorna tutto", versioni delle nuove
  installazioni) è entrato in `main` il 4/12/2026, come `2.0.0-beta.2`, su decisione di Andrea.

## Misure (2/12/2026)

Macchina di GitHub: 2 processori, 7,8 GB di memoria, 16 GB di disco liberi all'arrivo e 41 dopo aver tolto programmi
che lo stack non usa. Installare il login: tre minuti. "Ripristina un backup" di ingresso e login: 53 secondi.

## Misure (4/12/2026, giro 47308158360 sul commit `05b98c3`)

- **Prima installazione**: l'ingresso e' partito da Caddy 2.11.9 (quella di riserva: niente di piu' nuovo e
  assestato); il login da **Authentik 2026.8.7**, chiesta a GitHub e passata dal controllo di compatibilita', mentre
  la scheda dice 2026.8.6. La 2026.11.0, uscita da poco e di una versione principale nuova, non e' stata presa.
- **"Aggiorna tutto"**: sei passaggi in circa un minuto. Backup (2,2 MB), stack aggiornato alla versione finta,
  installazione dell'ingresso rifatta da sola (il giro ha aspettato i tre lavori che la console aveva messo in coda),
  controllo delle versioni, nessun modulo da aggiornare, collaudo passato. Finito con una cosa da guardare: Authentik
  2026.11.0 non installata, "e' una versione principale nuova".
- Non visto qui: un modulo aggiornato davvero dal giro (nessuno ne aveva una compatibile), e il giro con il TAK
  Server installato.
- Lo stesso giro sul ramo principale dopo l'unione (47311514277, commit `eda7247`, dieci minuti): riuscito, con gli
  stessi risultati.
