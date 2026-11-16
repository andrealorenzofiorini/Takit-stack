# Estensione di esempio

Un'estensione finta, da copiare. Mostra come si aggiunge un modulo a takit-stack **senza modificare
takit-stack**: l'estensione è una cartella a parte, che può stare in un altro repository, anche di altri.

Non installa niente e non va usata su un server: serve da modello e viene controllata dalle prove.

## Cosa contiene

| File | Cosa mostra |
|---|---|
| `moduli/meteo-esempio/modulo.json` | La scheda di un modulo nuovo, che usa interfacce dello stack (`https`, `tak-dati`) |
| `moduli/interfacce.json` | Un'interfaccia nuova (`meteo-dati`) che il modulo offre |
| `profili/centrale-con-meteo.json` | Un profilo che estende `centrale` e aggiunge il modulo |

## Provarla

Dalla cartella di takit-stack:

```
python3 strumenti/controlla.py --estensione esempi/estensione-di-esempio
python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio
```

Il primo comando controlla che l'estensione stia insieme allo stack. Il secondo dice che cosa comporterebbe
accendere il profilo: il modulo nuovo compare nell'ordine di accensione, con il suo indirizzo, il suo segreto
e quello che va salvato nelle copie.

## Per farne una vera

Vedi [docs/aggiungere-un-modulo.md](../../docs/aggiungere-un-modulo.md).
