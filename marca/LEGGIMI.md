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
| `tema.json` | Colori, carattere, misure e figura come dati, per le pagine dei moduli (vedi sotto) |
| `caratteri/` | I due file del carattere dello stack, con la loro licenza (vedi `caratteri/LEGGIMI.md`) |

## Come arriva sul server

1. L'ingresso (Caddy) pubblica le figure di questa cartella sotto l'indirizzo del login:
   `https://authentik.<dominio>/takit-marca/...` (solo `.svg`, `.png` e, dal 12/12/2026, i caratteri `.woff2`, in sola
   lettura). `authentik-custom.css` prende i caratteri da lì: stesso indirizzo del login, niente da fuori.
2. Il motore scrive per Authentik il file `login/takit-marca.yaml`: nome "takit", logo, iconcina, sfondo, colori,
   tema scuro di partenza, e la figura di ogni applicazione.
3. Authentik lo legge e lo applica da solo, entro qualche minuto.

Quale figura va a quale pagina lo dice `ICONE_DELLE_PAGINE` in `strumenti/motore.py`:
Sistema → `console`, Portale → `tak-portal`, Flussi → `node-red`, Rete radio → `rete-meshtastic`,
Revisione degli interventi → `revisione`, APRS → `aprs`. Una pagina senza figura qui mostra nel login le sue iniziali: ogni modulo
nuovo con una pagina dietro al login deve avere la sua (lo controlla `prove/prova_marca.py`).
L'applicazione di ICARO non è una pagina protetta: la crea il modulo "Hub di ICARO", che le dà la figura
`icone/icaro.svg` con lo stesso indirizzo delle altre (`FIGURA_DEL_MARCHIO` in `moduli/hub-icaro/servizi/icaro.py`;
senza questa cartella, l'icona dell'Hub). Dalla 2.5.3: prima teneva l'icona dell'Hub.

È l'unica figura con un disegno suo dentro la cornice, invece del tratto comune: riprende il soggetto dell'icona di
ICARO (curve di livello su tutto il riquadro, segnaposto pieno, due cerchi sotto la punta) perché la si riconosca. Le
curve sono disegnate apposta per lo stack, calcolate da un rilievo inventato, non ricalcate dall'originale. Le altre
figure tengono il tratto comune (lo controlla `prove/prova_marca.py`).

Per tornare all'aspetto di fabbrica di Authentik su un server: togliere questa cartella e rimettere a mano il
marchio da System > Brands (lo stack non lo riporta indietro da solo).

## L'aspetto per le pagine dei moduli (`tema.json`)

Dalla 2.4.4. Una pagina di un modulo che non è scritta in questo repository può avere lo stesso aspetto della console
leggendo `marca/tema.json` nella cartella dello stack:

| Voce | Che cos'è |
|---|---|
| `scuro`, `chiaro` | Due serie di nove colori scritti per esteso (`#rrggbb`), con i nomi della console (sotto) |
| `predefinito` | Quale delle due serie vale di partenza |
| `carattere` | Il carattere del testo, come nel foglio di stile della console. Il primo nome è Atkinson Hyperlegible Next; una pagina che non ha il file usa i nomi che seguono |
| `carattere_fisso` | Il carattere a larghezza fissa (indirizzi, chiavi, comandi), come `--mono` nella console |
| `caratteri` | I file dei caratteri nominati qui sopra: per ognuno `famiglia`, `file` (un `.woff2` di questa cartella) e `peso`. Una pagina che li sa prendere li copia accanto a sé e li usa da lì, senza internet |
| `dimensione` | La grandezza del testo, in px |
| `raggio` | L'arrotondamento dei riquadri, in px |
| `icona` | La figura della pagina, un file `.svg` di questa cartella |

I nove colori: `fondo`, `carta`, `bordo`, `testo`, `tenue`, `accento`, `bene`, `avviso`, `male`.

- **Rete radio**: mesh2tak dalla 1.32.0 lo legge ogni volta che riscrive la sua pagina (installazione, aggiornamento,
  gateway aggiunti o tolti) e ne prende colori, carattere, misure e figura (dalla 1.33.0 anche i file dei caratteri
  e il carattere a larghezza fissa, e mostra lo stato con soli pallini; la 1.32.0 ignora le voci che non conosce e
  scrive con il carattere del dispositivo); la pagina prende anche la forma delle
  pagine della console (titolo con la figura accanto, stato in una pillola, riquadri, pulsanti). In fondo alla pagina
  c'è il pulsante per passare dalla serie scura alla chiara, come nella console. Dopo un cambio dell'aspetto: pagina
  della rete → "Aggiorna il server", oppure aspettare il prossimo cambiamento ai gateway.
- Le voci devono restare quelle di `console/pagina.html`: lo controlla `prove/prova_marca.py`.
- Senza questo file le pagine dei moduli restano con il loro aspetto.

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
