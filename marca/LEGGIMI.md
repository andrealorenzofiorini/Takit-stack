# takit, il marchio (versione A "Quota")

Scelto da Andrea il 26/11/2026. Dalla alfa.46 lo stack lo applica da solo: non c'è niente da caricare a mano.

## Cosa c'è

| File | A cosa serve |
|---|---|
| `logo-dark.svg`, `logo-light.svg` | Marchio con scritta, per il tema scuro e per quello chiaro del login |
| `favicon.png` (e `favicon.svg`) | Iconcina della scheda del browser |
| `marchio.svg` | Solo il simbolo |
| `sfondo-accesso.svg` | Sfondo a curve di livello delle pagine di accesso |
| `icone/*.svg` | Figure delle applicazioni nella pagina iniziale del login |
| `authentik-custom.css` | I colori del login |
| `console-tema.css` | Gli stessi colori, come riferimento per altre pagine dello stack |
| `tema.json` | Gli stessi colori come dati, per le pagine dei moduli che li sanno prendere (vedi sotto) |

## Come arriva sul server

1. L'ingresso (Caddy) pubblica le figure di questa cartella sotto l'indirizzo del login:
   `https://authentik.<dominio>/takit-marca/...` (solo `.svg` e `.png`, in sola lettura).
2. Il motore scrive per Authentik il file `login/takit-marca.yaml`: nome "takit", logo, iconcina, sfondo, colori,
   tema scuro di partenza, e la figura di ogni applicazione.
3. Authentik lo legge e lo applica da solo, entro qualche minuto.

Quale figura va a quale pagina lo dice `ICONE_DELLE_PAGINE` in `strumenti/motore.py`:
Sistema → `console`, Portale → `tak-portal`, Flussi → `node-red`, Rete radio → `rete-meshtastic`,
Revisione degli interventi → `revisione`. Una pagina senza figura qui mostra nel login le sue iniziali: ogni modulo
nuovo con una pagina dietro al login deve avere la sua (lo controlla `prove/prova_marca.py`).
L'applicazione di ICARO tiene la figura che le dà l'Hub.

Per tornare all'aspetto di fabbrica di Authentik su un server: togliere questa cartella e rimettere a mano il
marchio da System > Brands (lo stack non lo riporta indietro da solo).

## I colori per le pagine dei moduli (`tema.json`)

Dalla 2.4.4. Una pagina di un modulo che non è scritta in questo repository può avere lo stesso aspetto della console
leggendo `marca/tema.json` nella cartella dello stack: due serie di nove colori, `scuro` e `chiaro`, e quale delle due
vale di partenza (`predefinito`). I nomi sono quelli della console: `fondo`, `carta`, `bordo`, `testo`, `tenue`,
`accento`, `bene`, `avviso`, `male`; i colori sono scritti per esteso (`#rrggbb`).

- **Rete radio**: mesh2tak dalla 1.32.0 li legge ogni volta che riscrive la sua pagina (installazione, aggiornamento,
  gateway aggiunti o tolti). Con due serie, in fondo alla pagina c'è il pulsante per passare dall'una all'altra, come
  nella console. Dopo un cambio dei colori: pagina della rete → "Aggiorna il server", oppure aspettare il prossimo
  cambiamento ai gateway.
- I colori devono restare quelli di `console/pagina.html`: lo controlla `prove/prova_marca.py`.
- Senza questo file le pagine dei moduli restano con i loro colori.

## Colori

| Nome | Codice | Uso |
|---|---|---|
| Ardesia | `#14181d` | Sfondo |
| Pannello | `#1e242b` | Riquadri e testata |
| Linea | `#2e3640` | Bordi |
| Segnale | `#ff7a1a` | Marchio, pulsante principale e scheda attiva della console |
| Segnale scuro | `#c2570c` | Pulsanti del login, che hanno la scritta bianca |
| Cielo | `#5ba8e6` | Informazioni |
| Neve | `#f2f4f6` | Testo |
| Grigio | `#a9b4c0` | Testo secondario |
| Attenzione | `#ffc02e` | Avvisi |
| Errore | `#ff6b5e` | Errori |

La scritta "takit" del logo è in Inter Bold (licenza OFL), convertita in tracciati: si vede uguale ovunque.

## Da sapere

- I colori del login passano da variabili che Authentik non documenta: una sua versione nuova può cambiarle. Se
  succede si vedono i colori di fabbrica, il login continua a funzionare.
- Le figure non passano dal deposito dei file di Authentik ma dall'ingresso: sullo stack il caricamento di file
  dalla pagina di Authentik è con ogni probabilità spento (vedi `docs/decisioni.md`), e così il marchio arriva con
  il repository, senza passi a mano.
