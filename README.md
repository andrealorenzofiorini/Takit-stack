# takit-stack

Uno stack modulare di cartografia e situational awareness basato su TAK, che funziona con o senza rete dati.
Nasce dall'esperienza di takit (CNSAS Varese). Repository privato.

**Stato: tappa 0.** Qui dentro oggi c'è il progetto, non ancora un sistema che si installa. Il server takit in
funzione non viene toccato da questo repository.

## L'idea in quattro righe

- Il sistema è fatto di **moduli**: TAK Server, login unico, portale, console, rete radio, carte e così via.
- Ogni modulo ha una **scheda** (`moduli/<nome>/modulo.json`) che dice cosa offre, cosa usa e cosa va salvato.
- Un **profilo** (`profili/`) è un insieme di moduli: il server centrale, il nodo da campo.
- Un modulo si può sostituire con un altro che offre le stesse cose, senza rifare il resto.

## Da dove cominciare a leggere

| File | Cosa trovi |
|---|---|
| [docs/quadro.md](docs/quadro.md) | Tutti i moduli in una tabella: cosa fanno, chi li fornisce oggi, chi usa cosa |
| [docs/architettura.md](docs/architettura.md) | Come stanno insieme i pezzi e perché |
| [docs/tappe.md](docs/tappe.md) | Il piano di lavoro, con cosa serve per chiudere ogni tappa |
| [docs/contratto-moduli.md](docs/contratto-moduli.md) | Come si scrive la scheda di un modulo |
| [docs/provenienza.md](docs/provenienza.md) | Da dove viene ogni pezzo e cosa si può o non si può copiare |
| [docs/decisioni.md](docs/decisioni.md) | Le decisioni prese, con la data |

## Cosa c'è già e cosa no

- **C'è**: la mappa completa dei moduli (15), dei punti di contatto tra loro (15) e dei due profili; un programma
  che controlla che la mappa stia insieme; le sue prove.
- **Non c'è ancora**: il programma che accende i moduli su una macchina (tappa 1), la console come portale dei
  moduli (tappa 2), il nodo da campo (tappa 4).

## Controllare le schede

Serve solo Python 3, niente altro da installare.

```
python3 strumenti/controlla.py                          # controlla schede e profili
python3 strumenti/controlla.py --scrivi-quadro          # riscrive docs/quadro.md dopo aver cambiato una scheda
python3 -m unittest discover -s prove -p "prova_*.py"   # le prove del programma di controllo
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

## Licenza

Da decidere prima di rendere pubblico il repository. `Takit-admin` e `mesh2tak` sono GPL-3.0.
