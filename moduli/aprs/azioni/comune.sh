# Pezzo comune ai pulsanti del modulo APRS che creano e registrano i certificati delle organizzazioni. Da solo non fa
# nulla: lo leggono con "source" i pulsanti, dopo comune.sh, per-i-servizi.sh e programmi.sh del TAK Server.
#
# Ogni organizzazione di aprs2tak ha un programma suo nel TAK Server, "aprs-<codice>", fatto come con "Crea il
# certificato per un programma" (moduli/nucleo-tak/servizi/programmi.sh: script ufficiale del pacchetto, mai
# amministratore) e registrato in SOLA SCRITTURA (certmod -ig) nel canale dell'organizzazione: aprs2tak scrive le
# posizioni in quel canale e non riceve niente dal TAK Server. Il certificato passa ad aprs2tak con il suo comando
# ("certificato", come il pacchetto di un programma: certificato, chiave senza password, autorita', indirizzo).
# Il nome "aprs-..." non e' quello di un utente del portale: il TAK Server gli da' i canali registrati qui.

APRS_PROGRAMMA=${TAKIT_PROVA_APRS:-/opt/aprs2tak/aprs2tak.py}
CHI_APRS=aprs

aprs() { python3 -I "$APRS_PROGRAMMA" "$@"; }

aprs_installato() {
  [ -f "$APRS_PROGRAMMA" ] && grep -q -- '--per-i-certificati' "$APRS_PROGRAMMA"
}

# Il pacchetto del programma per aprs2tak, consegnato con il suo comando. consegna_il_certificato CODICE NOME CANALE
consegna_il_certificato() {
  local oid=$1 nome=$2 canale=$3 tmp chiave certificato codice=0
  APRS_DIFETTO=""
  tmp=$(mktemp -d) || { APRS_DIFETTO="impossibile preparare i file del certificato."; return 1; }
  if ! VECCHIA="$PASS_CERT" openssl pkey -in "$FILES/$nome.key" -passin env:VECCHIA -out "$tmp/$nome.key" 2>/dev/null; then
    rm -rf "$tmp"; APRS_DIFETTO="impossibile rimuovere la password dalla chiave del programma \"$nome\"."; return 1
  fi
  if ! openssl x509 -in "$FILES/$nome.pem" -out "$tmp/$nome.pem" 2>/dev/null; then
    rm -rf "$tmp"; APRS_DIFETTO="il certificato del programma \"$nome\" non è leggibile."; return 1
  fi
  cat "$FILES/ca.pem" > "$tmp/ca.pem"
  [ -s "$FILES/root-ca.pem" ] && cat "$FILES/root-ca.pem" >> "$tmp/ca.pem"
  chiave=$(openssl pkey -in "$tmp/$nome.key" -pubout 2>/dev/null | openssl sha256 2>/dev/null)
  certificato=$(openssl x509 -in "$tmp/$nome.pem" -noout -pubkey 2>/dev/null | openssl sha256 2>/dev/null)
  if [ -z "$chiave" ] || [ "$chiave" != "$certificato" ]; then
    rm -rf "$tmp"; APRS_DIFETTO="la chiave non corrisponde al certificato del programma \"$nome\": certificato non consegnato."; return 1
  fi
  printf 'Server: %s\nPort: 8089\n' "$NOME_SERVER" > "$tmp/README.txt"
  if ! python3 -I - "$tmp" "$nome" <<'FINE_PY'
import os, sys, zipfile
cartella, nome = sys.argv[1:3]
with zipfile.ZipFile(os.path.join(cartella, "pacchetto.zip"), "w") as z:
    for f in (nome + ".pem", nome + ".key", "ca.pem", "README.txt"):
        z.write(os.path.join(cartella, f), f)
FINE_PY
  then
    rm -rf "$tmp"; APRS_DIFETTO="impossibile preparare il pacchetto del certificato."; return 1
  fi
  aprs certificato "$oid" --pacchetto "$tmp/pacchetto.zip" --programma "$nome" --canale "$canale" \
    > "$tmp/uscita.txt" 2>&1 || codice=$?
  if [ "$codice" -ne 0 ]; then
    APRS_DIFETTO="aprs2tak non ha accettato il certificato: $(tail -n 1 "$tmp/uscita.txt")"
  fi
  rm -rf "$tmp"
  return "$codice"
}

# Allinea i programmi del TAK Server alle organizzazioni di aprs2tak: crea il certificato delle organizzazioni nuove,
# lo registra nel canale scelto (in sola scrittura), lo consegna ad aprs2tak se e' cambiato, e revoca l'accesso dei
# programmi delle organizzazioni rimosse. Si puo' ripetere: quello che e' gia' allineato non si tocca.
# Lascia i conti in CERT_PRONTI, CERT_CONSEGNATI, CERT_REVOCATI e i problemi in CERT_ERRORI (uno per riga).
allinea_i_certificati() {
  local elenco oid canale impronta canale_cert programma stato nome registrato direzione impronta_tak f n
  local -A presenti=()
  CERT_PRONTI=0; CERT_CONSEGNATI=0; CERT_REVOCATI=0; CERT_ERRORI=()
  if ! elenco=$(aprs elenco --per-i-certificati 2>&1); then
    CERT_ERRORI+=("impossibile leggere le organizzazioni di aprs2tak: $(printf '%s' "$elenco" | tail -n 1)")
    return 1
  fi
  while IFS=$'\t' read -r oid canale impronta canale_cert programma stato; do
    [ -n "$oid" ] || continue
    nome="aprs-$oid"
    presenti[$nome]=1
    if ! nome_libero_per_un_programma "$nome"; then CERT_ERRORI+=("$oid: $PROGRAMMA_DIFETTO"); continue; fi
    if ! canale_del_programma_valido "$canale"; then CERT_ERRORI+=("$oid: $PROGRAMMA_DIFETTO"); continue; fi
    if ! certificato_del_programma_presente "$nome"; then
      echo "  creazione del certificato \"$nome\"..."
    fi
    if ! crea_il_programma "$nome"; then CERT_ERRORI+=("$oid: $PROGRAMMA_DIFETTO"); continue; fi
    registrato=$(sed -n 1p "$PROGRAMMI/$nome" 2>/dev/null); direzione=$(sed -n 2p "$PROGRAMMI/$nome" 2>/dev/null)
    if [ "$registrato" != "$canale" ] || [ "$direzione" != scrive ] || [ -f "$PROGRAMMI/$nome.tolto" ]; then
      echo "  registrazione di \"$nome\" nel canale \"$canale\", in sola scrittura..."
      if ! registra_il_programma "$nome" "$canale" scrive "$CHI_APRS"; then
        CERT_ERRORI+=("$oid: $PROGRAMMA_DIFETTO"); continue
      fi
    fi
    impronta_tak=$(openssl x509 -in "$FILES/$nome.pem" -outform DER 2>/dev/null | sha256sum | cut -d' ' -f1)
    if [ "$impronta" != "$impronta_tak" ] || [ "$canale_cert" != "$canale" ] || [ "$programma" != "$nome" ]; then
      echo "  consegna del certificato \"$nome\" ad aprs2tak..."
      if ! consegna_il_certificato "$oid" "$nome" "$canale"; then CERT_ERRORI+=("$oid: $APRS_DIFETTO"); continue; fi
      CERT_CONSEGNATI=$((CERT_CONSEGNATI + 1))
    fi
    CERT_PRONTI=$((CERT_PRONTI + 1))
  done <<< "$elenco"
  # le organizzazioni rimosse: il loro programma non ha piu' canali nel TAK Server (non e' una revoca del certificato)
  for f in "$PROGRAMMI"/aprs-*; do
    [ -f "$f" ] || continue
    n=$(basename "$f")
    case "$n" in *.tolto) continue ;; esac
    [ "$(sed -n 3p "$f")" = "$CHI_APRS" ] || continue
    [ -f "$f.tolto" ] && continue
    [ -n "${presenti[$n]:-}" ] && continue
    echo "  revoca dell'accesso di \"$n\" (organizzazione rimossa)..."
    if togli_il_programma "$n"; then CERT_REVOCATI=$((CERT_REVOCATI + 1)); else CERT_ERRORI+=("$n: $PROGRAMMA_DIFETTO"); fi
  done
  [ "${#CERT_ERRORI[@]}" -eq 0 ]
}
