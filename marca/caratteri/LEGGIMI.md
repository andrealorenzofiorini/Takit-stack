# I caratteri dello stack

La console scrive con **Atkinson Hyperlegible Next** e, per indirizzi, porte e comandi, con **Atkinson Hyperlegible
Mono**. Sono caratteri disegnati perché le lettere non si confondano tra loro (0 e O, 1, l e I): in una pagina
piena di porte, nomi di certificati e password è quello che serve.

Stanno qui dentro perché la console deve funzionare anche su un server senza internet: la pagina non carica niente
da fuori. La console li consegna da `/caratteri/<file>`, e solo questi due file. Stanno tra i file del marchio, e
`tema.json` li elenca (voce `caratteri`), perché li possano prendere anche le pagine dei moduli: la pagina della rete
radio lo fa da mesh2tak 1.33.0. Il login li prende dall'ingresso, sotto `/takit-marca/caratteri/`
(`authentik-custom.css`).

| File | Che cos'è | Da dove viene |
|---|---|---|
| `AtkinsonHyperlegibleNext-wght.woff2` | Il carattere del testo, tutti i pesi da 200 a 800 in un file | `fonts/webfonts/AtkinsonHyperlegibleNext[wght].woff2` di https://github.com/googlefonts/atkinson-hyperlegible-next, commit `7925f50` |
| `AtkinsonHyperlegibleMono-wght.woff2` | Il carattere a larghezza fissa, pesi da 200 a 800 | `fonts/webfonts/AtkinsonHyperlegibleMono[wght].woff2` di https://github.com/googlefonts/atkinson-hyperlegible-next-mono, commit `154d503` |
| `OFL-*.txt` | La licenza di ognuno | Dagli stessi repository |

I file sono quelli pubblicati, non modificati. Licenza: SIL Open Font License 1.1, che permette di usarli e di
distribuirli insieme a un programma; il testo intero è nei due file `OFL-*.txt`, che vanno tenuti accanto ai
caratteri.

Se i file mancano la console funziona lo stesso, con il carattere del dispositivo.
