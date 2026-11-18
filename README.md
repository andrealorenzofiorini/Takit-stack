# takit-stack

Uno stack modulare di cartografia e situational awareness basato su TAK, che funziona con o senza rete dati.
Nasce dall'esperienza di takit (CNSAS Varese). Repository privato.

**Stato: tappa 0.** Qui dentro oggi c'è il progetto, non ancora un sistema che si installa. Il server takit in
funzione non viene toccato da questo repository.

## L'idea in cinque righe

- Il sistema è fatto di **moduli**: TAK Server, login unico, portale, console, rete radio, carte e così via.
- Ogni modulo ha una **scheda** (`moduli/<nome>/modulo.json`) che dice cosa offre, cosa usa e cosa va salvato.
- Un **profilo** (`profili/`) è un insieme di moduli: il server centrale, il nodo da campo.
- Un modulo si può sostituire con un altro che offre le stesse cose, senza rifare il resto.
- Lo stack **si allarga senza essere modificato**: un modulo nuovo può vivere in un'estensione, cioè in una
  cartella o in un repository a parte, anche di altri.

## Da dove cominciare a leggere

| File | Cosa trovi |
|---|---|
| [docs/quadro.md](docs/quadro.md) | Tutti i moduli in una tabella: cosa fanno, chi li fornisce oggi, chi usa cosa |
| [docs/architettura.md](docs/architettura.md) | Come stanno insieme i pezzi e perché |
| [docs/tappe.md](docs/tappe.md) | Il piano di lavoro, con cosa serve per chiudere ogni tappa |
| [docs/aggiungere-un-modulo.md](docs/aggiungere-un-modulo.md) | Come si aggiunge un modulo, passo per passo |
| [docs/contratto-moduli.md](docs/contratto-moduli.md) | Tutte le voci di schede, profili ed estensioni |
| [docs/provenienza.md](docs/provenienza.md) | Da dove viene ogni pezzo e cosa si può o non si può copiare |
| [docs/console.md](docs/console.md) | La console: come è fatta, che cosa può fare un pulsante, come provarla |
| [docs/laboratorio.md](docs/laboratorio.md) | Che cosa serve e che cosa si fa alla prima prova su un server |
| [docs/decisioni.md](docs/decisioni.md) | Le decisioni prese, con la data |

## Cosa c'è già e cosa no

- **C'è**: la mappa completa dei moduli (15), dei punti di contatto tra loro (15) e dei due profili; il programma
  che controlla che la mappa stia insieme; il piano di un profilo (ordine di accensione, indirizzi, segreti, copie,
  controlli); le estensioni, con un esempio; la creazione guidata di un modulo; la console che legge le schede;
  la sorveglianza che misura i moduli e avvisa per email; le copie cifrate di tutto quello che le schede
  dichiarano; il motore che prepara e accende i moduli. L'installazione di un modulo alla volta dalla console. 192 prove, tutte con servizi finti.
- **Non c'è ancora**: una prova su un server vero (niente di tutto questo è mai stato acceso su una macchina);
  i servizi di TAK Server e del portale; i collegamenti tra i moduli; il nodo da campo (tappa 4).

## I comandi

Serve solo Python 3, niente altro da installare.

```
python3 strumenti/controlla.py                          # controlla schede e profili
python3 strumenti/piano.py centrale                     # che cosa comporta accendere un profilo
python3 strumenti/nuovo_modulo.py droni --nome "Droni"  # crea la scheda di un modulo nuovo
python3 strumenti/controlla.py --scrivi-quadro          # riscrive docs/quadro.md dopo aver cambiato una scheda
python3 -m unittest discover -s prove -p "prova_*.py"   # tutte le prove
python3 console/takit_console.py anteprima --impianto FILE --esce pagina.html   # la console in un file solo
python3 strumenti/motore.py prepara --impianto FILE --esce CARTELLA             # che cosa farebbe su un server
python3 strumenti/salute.py stato --impianto FILE                               # quali moduli rispondono
python3 strumenti/copie.py copia --impianto FILE                                # una copia di sicurezza adesso
```

Con un'estensione si aggiunge `--estensione CARTELLA`:

```
python3 strumenti/controlla.py --estensione esempi/estensione-di-esempio
python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio
```

Le stesse verifiche girano da sole su GitHub a ogni modifica.

## Gli altri repository

| Repository | Cosa contiene | Rapporto con questo |
|---|---|---|
| `Takit-admin` (privato) | Console di amministrazione, copie, sorveglianza, collegamento ICARO, in funzione sul server takit | Resta dov'è: il server si aggiorna da lì. Qui è richiamato come modulo |
| `mesh2tak` (pubblico) | Gateway radio e pagina della rete | Resta dov'è: server e gateway si aggiornano da lì. Qui è richiamato come modulo |

## Regole

1. Nessun segreto in questo repository: nelle schede va solo il nome dei segreti, mai il valore.
2. Il codice di altri progetti non si copia qui dentro: si richiama per versione (vedi `docs/provenienza.md`).
3. Dopo aver cambiato una scheda: `--scrivi-quadro`, poi le prove.
4. Lo stack deve passare il controllo da solo: non dipende mai da un'estensione.

## Licenza

**AGPL-3.0-or-later** (GNU Affero General Public License, versione 3 o successive). Vedi [LICENSE](LICENSE).

In parole semplici: lo stack si può usare, studiare, modificare e passare ad altri, senza pagare nulla. Chi
lo modifica e lo fa usare ad altri, anche solo attraverso la rete come fa la console, deve offrire a quelle
persone il sorgente della sua versione, con la stessa licenza. Per questo la console porta in ogni pagina il
collegamento al sorgente.

Fino al 18/11/2026 la licenza era GPL-3.0. È cambiata, per decisione di chi ha scritto lo stack, per poter
riusare pezzi di infra-TAK, che è AGPL-3.0: quali pezzi, e da dove vengono, è scritto in
`docs/provenienza.md`. `Takit-admin` e `mesh2tak` restano nei loro repository, con la loro licenza (GPL-3.0).
