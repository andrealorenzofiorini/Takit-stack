# Estensione di esempio

Un'estensione finta, da copiare. Mostra come si aggiunge un modulo a takit-stack **senza modificare
takit-stack**: l'estensione è una cartella a parte, che può stare in un altro repository, anche di altri.

Non installa niente e non va usata su un server: serve da modello e viene controllata dalle prove.

## Cosa contiene

| File | Cosa mostra |
|---|---|
| `moduli/meteo-esempio/modulo.json` | La scheda di un modulo nuovo, che usa interfacce dello stack (`https`, `tak-dati`) |
| `moduli/interfacce.json` | Un'interfaccia nuova (`meteo-dati`) che il modulo offre |
| `profili/centrale-con-meteo.json` | Un profilo che estende `centrale` e aggiunge il modulo, tra gli `aggiuntivi`: nella console sta in "Moduli aggiuntivi", si installa su richiesta e si può togliere |

## Provarla

Dalla cartella di takit-stack:

```
python3 strumenti/controlla.py --estensione esempi/estensione-di-esempio
python3 strumenti/piano.py centrale-con-meteo --estensione esempi/estensione-di-esempio
```

Il primo comando controlla che l'estensione stia insieme allo stack. Il secondo dice che cosa comporterebbe
accendere il profilo: il modulo nuovo compare nell'ordine di accensione, con il suo indirizzo, il suo segreto
e quello che va salvato nelle copie.

## Il pulsante nella console

Il modulo di esempio porta anche un pulsante suo, "Prova il pulsante", e il collegamento "Apri il meteo". Sono
scritti nella sua scheda (`azioni` e `pagina`, formato 2); il file lanciato è `moduli/meteo-esempio/azioni/prova.sh`
e non fa nulla di vero. Serve a dimostrare che un modulo aggiunto da fuori compare nella console con la sua
linguetta senza che la console venga toccata: è una delle prove automatiche.

## Per farne una vera

Vedi [docs/aggiungere-un-modulo.md](../../docs/aggiungere-un-modulo.md).
