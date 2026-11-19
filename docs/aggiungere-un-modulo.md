# Aggiungere un modulo

Lo stack è fatto per crescere. Questa guida dice come si aggiunge un modulo e quali garanzie dà lo stack a chi
lo fa.

## Le garanzie

1. **Un modulo è una cartella con una scheda.** Lo stack la trova da sola: non c'è un elenco centrale da
   aggiornare e non c'è codice da toccare.
2. **Un modulo può vivere fuori da questo repository**, in una *estensione*: una cartella fatta allo stesso modo
   (`moduli/`, `profili/`), che può stare in un altro repository, anche di altri.
3. **Un'estensione aggiunge, non sostituisce.** Può portare moduli, interfacce e profili nuovi; non può
   ridefinire quelli che esistono. Così un'estensione non può rompere lo stack di nascosto.
4. **I moduli si parlano per interfacce, non per nome.** Per cambiare un pezzo si scrive un modulo che offre le
   stesse interfacce e un profilo che usa quello al posto dell'altro.
5. **Tutti gli strumenti leggono le stesse schede.** Un modulo nuovo compare nel controllo e nel piano; quando ci
   saranno, anche nel motore, nella console, nelle copie e nella sorveglianza, senza modifiche a nessuno di loro.
6. **Il formato delle schede ha un numero.** Le schede scritte oggi resteranno leggibili. Le voci che un formato
   non conosce vengono ignorate e segnalate; quelle che iniziano con `x-` sono libere.

L'estensione di esempio in [`esempi/estensione-di-esempio`](../esempi/estensione-di-esempio/) dimostra tutto
questo ed è controllata dalle prove a ogni modifica.

## Dove metterlo

| Caso | Dove |
|---|---|
| Fa parte del prodotto e serve a tutti | In questo repository, cartella `moduli/` |
| Serve solo a una squadra, è di altri, o è una prova | In un'estensione |

Nel dubbio: estensione. Si sposta dentro in un secondo momento, senza cambiare la scheda.

## I passi

Gli esempi creano un modulo `droni` in un'estensione chiamata `mia-estensione`, accanto alla cartella di
takit-stack. Per crearlo dentro questo repository basta togliere `--in ...` e `--estensione ...`.

### 1. Crea la scheda

```
python3 strumenti/nuovo_modulo.py droni --nome "Droni" --in ../mia-estensione
```

Nasce `../mia-estensione/moduli/droni/modulo.json`, già scritta nel modo giusto.

### 2. Completa la scheda

Apri il file e scrivi, in parole semplici:

- `descrizione`: che cosa fa;
- `richiede`: quali moduli devono esserci perché parta;
- `usa`: le interfacce di cui non può fare a meno; `usa_se_presente`: quelle che usa solo se ci sono;
- `offre`: le interfacce che mette a disposizione degli altri;
- `indirizzi`: i sottodomini e le porte che occupa;
- `segreti`: i **nomi** dei segreti che gli servono (mai i valori);
- `dati`: che cosa va salvato nelle copie, e che cosa si perde senza;
- `controllo`: come si capisce da fuori se funziona.

Tutte le voci sono spiegate in [contratto-moduli.md](contratto-moduli.md). Le interfacce che esistono sono in
[quadro.md](quadro.md).

### 3. Se offre qualcosa di nuovo, aggiungi l'interfaccia

Crea `../mia-estensione/moduli/interfacce.json`:

```json
{
  "formato": 1,
  "interfacce": [
    {"id": "droni-posizioni", "nome": "Posizioni dei droni", "descrizione": "Dove sono i droni in volo."}
  ]
}
```

### 4. Mettilo in un profilo

Senza toccare i profili di takit-stack, crea un profilo che ne estende uno. File
`../mia-estensione/profili/centrale-con-droni.json`:

```json
{
  "formato": 1,
  "id": "centrale-con-droni",
  "nome": "Server centrale con i droni",
  "descrizione": "Tutto il server centrale, più il modulo dei droni.",
  "stato": "bozza",
  "estende": "centrale",
  "moduli": ["droni"],
  "aggiuntivi": ["droni"],
  "esterni": []
}
```

Con `aggiuntivi` il modulo nuovo è una funzione in più: nella console sta in "Moduli aggiuntivi", si installa
solo quando chi amministra lo chiede e si può disinstallare (i suoi dati restano sul server). Senza quella
voce sarebbe un modulo necessario: da installare con la prima installazione, e non si potrebbe togliere.

### 5. Controlla

```
python3 strumenti/controlla.py --estensione ../mia-estensione
```

Se qualcosa non torna, il messaggio dice in quale file e che cosa correggere.

### 6. Guarda il piano

```
python3 strumenti/piano.py centrale-con-droni --estensione ../mia-estensione
```

Il modulo compare nell'ordine di accensione, con i suoi indirizzi, i suoi segreti, quello che entra nelle copie
e quello che la sorveglianza controlla.

### 7. Dagli un pulsante (facoltativo)

Un modulo può portare nella console i suoi pulsanti. Servono due cose:

1. un file `.sh` dentro la cartella del modulo, per esempio `moduli/droni/azioni/controlla.sh`;
2. nella scheda, `"formato": 2` e la voce `azioni`:

```json
"azioni": [
  {"id": "controlla", "nome": "Controlla i droni", "descrizione": "Dice quali droni rispondono.",
   "file": "azioni/controlla.sh", "argomenti": [], "evidenza": true}
]
```

Poi `controlla.py`, come al passo 5: se il file manca o la voce è scritta male lo dice. La console non va
toccata: alla prossima lettura delle schede il modulo ha la sua linguetta e il suo pulsante.

Il file gira come amministratore del server e riceve solo gli argomenti fissi scritti nella scheda. Che cosa può
fare, che cosa riceve e come scrivere il testo che stampa è in [console.md](console.md). Un esempio completo è
in `esempi/estensione-di-esempio/moduli/meteo-esempio/`.

### 8. Rendilo misurabile, copiabile, accendibile (facoltativo)

Con `"formato": 3` la scheda può dire alla macchina tre cose in più:

```json
"controllo": {"tipo": "http", "bersaglio": "pagina dei droni", "porta": 8200},
"dati": [{"nome": "voli", "tipo": "cartella", "nota": "Lo storico dei voli.", "percorso": "voli"}],
"servizi": {"file": "servizi/compose.yaml"}
```

- con `controllo.porta` la console mostra il pallino verde o rosso e la sorveglianza avvisa se il modulo cade;
- con `dati[].percorso` (o `esporta`) le copie di ogni notte prendono anche i suoi dati;
- con `servizi` il motore lo accende insieme agli altri.

Nessuno dei tre programmi va toccato. Le voci sono descritte in [contratto-moduli.md](contratto-moduli.md).

### 9. Un pulsante che chiede una password e lascia un file (facoltativo)

Con `"formato": 4` un pulsante può chiedere una password scelta sul momento e consegnare un file, per esempio
un certificato:

```json
{"id": "certificato", "nome": "Consegna il certificato", "descrizione": "Lo prepara e te lo fa scaricare.",
 "file": "azioni/certificato.sh", "argomenti": [],
 "chiede": [{"id": "password", "nome": "Password per il certificato", "descrizione": "", "tipo": "password-nuova"}],
 "consegna": {"nome": "certificato.p12", "descrizione": "Il tuo certificato.", "minuti": 15}}
```

Nel file `.sh` la password si legge dall'ingresso (`IFS= read -r password`) e il file si scrive in
`$TAKIT_CONSEGNA`. Al resto pensa la console: la password non resta scritta da nessuna parte e il file si
scarica una volta sola. Un esempio vero è `moduli/nucleo-tak/azioni/certificato-amministratore.sh`.

## Sostituire un modulo

Un'estensione non può ridefinire un modulo esistente. Per cambiare un pezzo:

1. si scrive un modulo nuovo, con un altro nome, che **offre le stesse interfacce** (per esempio un login più
   leggero che offre `ldap`);
2. si scrive un profilo che usa quello al posto dell'altro.

Il controllo verifica che il profilo resti chiuso: se il modulo nuovo non offre tutto quello che gli altri usano,
lo dice.

## Cosa non si può ancora fare

- **Dire che tutto è stato provato su un server.** Installazione, ingresso, login e TAK Server girano sul
  server di prova; sorveglianza, copie e ripristino sono ancora provati solo con servizi finti (vedi
  [laboratorio.md](laboratorio.md)).

A ogni tappa l'estensione di esempio cresce insieme allo stack: se il modulo di esempio smette di entrare senza
modifiche, le prove si fermano.
