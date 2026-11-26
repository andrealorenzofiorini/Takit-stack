# takit, kit grafico (versione A "Quota")

## Cosa c'è

| File | A cosa serve |
|---|---|
| `logo-dark.svg` | Marchio con scritta, per il tema scuro |
| `logo-light.svg` | Marchio con scritta, per il tema chiaro |
| `marchio.svg` | Solo il simbolo |
| `favicon.svg` | Iconcina della scheda del browser |
| `sfondo-accesso.svg` | Sfondo a curve di livello per le pagine di accesso |
| `icone/*.svg` | Icone delle applicazioni nella pagina di Authentik: console, tak-server, tak-portal, rete-meshtastic, icaro, node-red, aprs, backup, posta |
| `authentik-custom.css` | Colori da incollare nel campo "Custom CSS" del brand |
| `authentik-attributi.yaml` | Attributi del brand: forza il tema scuro |
| `console-tema.css` | Colori e caratteri da usare nella console dello stack |

## Colori

| Nome | Codice | Uso |
|---|---|---|
| Ardesia | `#14181D` | Sfondo |
| Pannello | `#1E242B` | Riquadri e testata |
| Linea | `#2E3640` | Bordi |
| Segnale | `#FF7A1A` | Marchio, pulsante principale, scheda attiva |
| Cielo | `#5BA8E6` | Stato regolare, informazioni |
| Neve | `#F2F4F6` | Testo |
| Grigio | `#A9B4C0` | Testo secondario |
| Attenzione | `#FFC02E` | Avvisi |
| Errore | `#FF6B5E` | Errori |

Caratteri: Space Grotesk per i titoli, Inter per il testo. La scritta "takit" del logo è disegnata in Inter Bold e convertita in tracciati, quindi si vede uguale ovunque.

## Dove vanno in Authentik

1. Interfaccia di amministrazione, Customization > Files: caricare logo, favicon, sfondo e icone.
2. System > Brands, modifica del brand:
   - Title: `takit`
   - Logo: `logo-%(theme)s.svg` (sceglie da solo la versione chiara o scura)
   - Favicon: `favicon.svg`
   - Default flow background: `sfondo-accesso.svg`
   - Custom CSS: il contenuto di `authentik-custom.css`
   - Attributes: il contenuto di `authentik-attributi.yaml`
3. Applications > Applications: per ogni applicazione, campo Icon con il file corrispondente della cartella `icone`.

Nota: il colore arancio dei pulsanti di Authentik usa una variabile non documentata. Va verificato sul server di prova e può cambiare con gli aggiornamenti.
