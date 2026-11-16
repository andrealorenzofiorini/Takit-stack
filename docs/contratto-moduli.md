# Il contratto dei moduli

Ogni modulo ha una cartella `moduli/<nome>/` con dentro una scheda, `modulo.json`. La scheda è il contratto tra
il modulo e il resto dello stack: chi la legge sa cosa aspettarsi senza aprire il codice del modulo.

Formato 1. Tutte le voci sono obbligatorie; un elenco può essere vuoto.

## Le voci

| Voce | Cosa contiene |
|---|---|
| `formato` | `1` |
| `id` | Il nome del modulo: lettere minuscole, cifre, trattini. Uguale al nome della cartella |
| `nome` | Il nome che si legge nella console |
| `descrizione` | Una o due frasi, in parole semplici |
| `tipo` | `servizio` (lo stack lo accende), `strumento` (un programma di gestione), `esterno` (gira su una macchina di altri: lo stack ne tiene solo il collegamento) |
| `stato` | `previsto`, `in-lavorazione`, `pronto`: a che punto è **in questo stack** |
| `oggi` | `fornitore` (`infra-TAK`, `takit`, `esterno`, `nessuno`) e `nota`: com'è la situazione sul server di oggi |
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
| `richiamato` | Codice nostro che vive in un altro repository (`Takit-admin`, `mesh2tak`) |
| `servizio-esterno` | Non si installa: ci si collega |
| `da-scrivere` | Non esiste ancora |

### `indirizzi`

Ogni voce ha `tipo` (`sottodominio` o `porta`), `valore` e `accesso`:
`pubblico`, `login`, `login-amministratori`, `certificato`, `chiave-ssh`.

### `controllo`

`tipo` è `tcp`, `http`, `stato` (si guarda un dato che il modulo scrive, per esempio la data dell'ultima copia)
o `nessuno`. `bersaglio` dice che cosa si controlla.

## Le interfacce

L'elenco è in `moduli/interfacce.json`. Per aggiungerne una: `id`, `nome`, `descrizione`, ed eventualmente
`"esterna": true` se la fornisce un servizio fuori dallo stack.

## Un esempio

```json
{
  "formato": 1,
  "id": "sorveglianza",
  "nome": "Sorveglianza",
  "descrizione": "Ogni dieci minuti esegue il 'controllo' dichiarato da ogni modulo e avvisa per email.",
  "tipo": "strumento",
  "stato": "previsto",
  "oggi": {"fornitore": "takit", "nota": "sorveglianza.sh di Takit-admin."},
  "origine": {"progetto": "Takit-admin", "indirizzo": "https://github.com/...", "licenza": "GPL-3.0", "uso": "richiamato"},
  "richiede": [],
  "offre": [],
  "usa": ["posta"],
  "usa_se_presente": [],
  "indirizzi": [],
  "segreti": ["SORVEGLIANZA_CAMPANELLO"],
  "dati": [],
  "controllo": {"tipo": "stato", "bersaglio": "ultimo giro di controlli da meno di 30 minuti"}
}
```

## Cosa controlla `strumenti/controlla.py`

Su ogni scheda:
- ci sono tutte le voci, del tipo giusto, con valori ammessi;
- `id` uguale al nome della cartella;
- le interfacce nominate esistono; nessun modulo offre un'interfaccia esterna;
- porte tra 1 e 65535, sottodomini scritti bene;
- in `segreti` ci sono solo nomi in maiuscolo: un valore viene rifiutato;
- ogni dato dice cosa si perde senza.

Su tutti i moduli insieme:
- i moduli richiesti esistono e non ci sono dipendenze in giro (A richiede B che richiede A);
- ogni interfaccia usata è offerta da qualcuno.

Su ogni profilo:
- i moduli esistono, e ognuno trova nel profilo quelli che richiede;
- ogni interfaccia usata è offerta da un modulo **del profilo**;
- i servizi esterni usati sono tra quelli che il profilo prevede;
- nessun sottodominio e nessuna porta sono usati due volte.

Segnala senza fermarsi (sezione "Da guardare" del quadro): licenze non verificate, moduli fuori da ogni profilo,
interfacce che nessuno usa ancora.

## Cosa arriverà nel formato 2

Non è nel formato 1 di proposito: si aggiunge quando serve davvero.

- **`servizi`**: il file Docker Compose del modulo, che il motore mette insieme agli altri (tappa 1).
- **`azioni`**: i pulsanti del modulo nella console, con lo stesso schema di `catalogo.json` di `Takit-admin`
  (tappa 2).
- **`pagina`**: la pagina propria del modulo, mostrata dentro la console (tappa 2).
- **`utenti`**: cosa fare quando un utente viene creato o tolto (tappa 3).
