# Certificato di amministratore per gli altri moduli dello stack (interfaccia "tak-api"). Da solo non fa nulla:
# lo legge dopo.sh con "source", dopo comune.sh.
#
# Un modulo che parla con il TAK Server (il portale, per esempio) lo fa come ogni altro programma: sulla porta
# 8443, presentando un certificato. Qui gli si prepara un certificato tutto suo, "takit-servizi", distinto da
# quello dell'amministratore in carne e ossa: cosi' nel registro del TAK Server si distingue chi ha fatto che
# cosa, e se ne puo' revocare uno senza toccare l'altro.
#   - Il certificato lo crea lo script ufficiale del pacchetto, nel contenitore ufficiale dei certificati, come
#     quello dell'amministratore (guida, Appendice B): ./makeCert.sh client takit-servizi
#   - Lo si registra come amministratore con il comando della guida: UserManager.jar certmod -A
#   - Agli altri moduli se ne lascia una copia protetta da una password sua (il segreto TAK_SERVIZI_PASSWORD),
#     non da quella dei certificati del TAK Server, insieme alle autorita' con cui riconoscere il server.
#     La cifratura della copia (3DES) e' quella gia' usata per il certificato consegnato all'amministratore.

NOME_SERVIZI=takit-servizi
PER_I_SERVIZI="$TAKIT_DATI/nucleo-tak/per-i-servizi"
QUI_PER_I_SERVIZI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Dentro il contenitore: la cartella dei certificati del server e' montata al posto di quella del contenitore.
COMANDO_DEL_CERTIFICATO='
set -u
cd /tak/certs || exit 10
[ -s files/ca.pem ] && [ -s files/ca-do-not-share.key ] || { echo "MANCA: l autorita che firma"; exit 11; }
./makeCert.sh client "$NOME" || exit 14
for f in "$NOME.pem" "$NOME.key"; do [ -s "files/$f" ] || { echo "MANCA: $f"; exit 15; }; done
'

# Crea (se manca), registra e lascia agli altri moduli il certificato. Si puo' rilanciare.
# Lascia in SERVIZI_CAMBIATO qualcosa se la copia per gli altri moduli e' stata rifatta.
certificato_per_i_servizi() {
  local pass impronta registrato="" errore
  SERVIZI_CAMBIATO=""
  pass=$(segreto TAK_SERVIZI_PASSWORD)
  if [ -z "$pass" ]; then
    echo "ERRORE: tra i segreti manca TAK_SERVIZI_PASSWORD. Premi di nuovo \"Aggiorna l'installazione\": lo crea il motore."
    return 1
  fi
  command -v openssl >/dev/null 2>&1 || { echo "ERRORE: su questo server manca openssl."; return 1; }

  if [ ! -s "$FILES/$NOME_SERVIZI.pem" ] || [ ! -s "$FILES/$NOME_SERVIZI.key" ]; then
    if ! dati_dell_autorita; then
      echo "ERRORE: non posso creare il certificato per gli altri moduli: $AUT_DIFETTO"
      return 1
    fi
    if ! "$D" image inspect takit/tak-ca:corrente >/dev/null 2>&1; then
      (cd "$APERTO" && costruisci_il_contenitore_dei_certificati) || return 1
    fi
    echo "  creo il certificato \"$NOME_SERVIZI\"..."
    # la password dei certificati e i dati passano dall'ambiente, non dalla riga di comando
    if ! CAPASS="$PASS_CERT" STATE="$AUT_REGIONE" CITY="$AUT_CITTA" ORGANIZATION="$AUT_ORG" \
         ORGANIZATIONAL_UNIT="$AUT_UNITA" NOME="$NOME_SERVIZI" \
         "$D" run --rm --network none --user 0:0 --entrypoint /bin/bash \
           -e CAPASS -e STATE -e CITY -e ORGANIZATION -e ORGANIZATIONAL_UNIT -e NOME \
           -v "$FILES:/tak/certs/files" takit/tak-ca:corrente -c "$COMANDO_DEL_CERTIFICATO" \
           > "$REGISTRI/certificato-servizi.log" 2>&1; then
      echo "ERRORE: lo script del pacchetto non ha creato il certificato. Ultime righe (il resto e' in $REGISTRI/certificato-servizi.log):"
      tail -n 15 "$REGISTRI/certificato-servizi.log" | nascondi
      return 1
    fi
    permessi_del_pacchetto
    echo "  ✔ certificato \"$NOME_SERVIZI\" creato (vale fino al $(scadenza "$FILES/$NOME_SERVIZI.pem"))"
  fi

  for _ in 1 2 3 4 5 6; do
    if "$D" exec "$SERVER" bash -c "cd /opt/tak && java -jar utils/UserManager.jar certmod -A certs/files/$NOME_SERVIZI.pem" >/dev/null 2>&1; then
      registrato=si; break
    fi
    sleep "${TAKIT_ATTESA_PARTI:-15}"
  done
  if [ -z "$registrato" ]; then
    echo "ERRORE: non sono riuscito a registrare il certificato per gli altri moduli. Riprova con \"Aggiorna l'installazione\"."
    return 1
  fi

  impronta=$(sha256sum "$FILES/$NOME_SERVIZI.pem" | cut -d' ' -f1)
  if [ ! -s "$PER_I_SERVIZI/$NOME_SERVIZI.p12" ] \
     || [ "$(cat "$PER_I_SERVIZI/$NOME_SERVIZI.sha256" 2>/dev/null)" != "$impronta" ] \
     || ! cmp -s "$FILES/ca.pem" "$PER_I_SERVIZI/ca.pem" \
     || ! NUOVA="$pass" openssl pkcs12 -in "$PER_I_SERVIZI/$NOME_SERVIZI.p12" -passin env:NUOVA -noout >/dev/null 2>&1; then
    mkdir -p "$PER_I_SERVIZI"
    chmod 700 "$PER_I_SERVIZI"
    rm -f "$PER_I_SERVIZI/$NOME_SERVIZI.p12" "$PER_I_SERVIZI/$NOME_SERVIZI.sha256"
    # le due password passano dall'ambiente del solo comando openssl, mai dalla riga di comando
    if ! errore=$(umask 077; VECCHIA="$PASS_CERT" NUOVA="$pass" openssl pkcs12 -export \
          -in "$FILES/$NOME_SERVIZI.pem" -inkey "$FILES/$NOME_SERVIZI.key" -passin env:VECCHIA -passout env:NUOVA \
          -name "$NOME_SERVIZI" -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 \
          -out "$PER_I_SERVIZI/$NOME_SERVIZI.p12" 2>&1) \
       || ! NUOVA="$pass" openssl pkcs12 -in "$PER_I_SERVIZI/$NOME_SERVIZI.p12" -passin env:NUOVA -noout >/dev/null 2>&1; then
      rm -f "$PER_I_SERVIZI/$NOME_SERVIZI.p12"
      echo "ERRORE: non sono riuscito a preparare la copia del certificato per gli altri moduli."
      printf '%s\n' "${errore:-}" | tail -n 3 | nascondi
      return 1
    fi
    cp "$FILES/ca.pem" "$PER_I_SERVIZI/ca.pem"
    chmod 600 "$PER_I_SERVIZI/$NOME_SERVIZI.p12" "$PER_I_SERVIZI/ca.pem"
    printf '%s\n' "$impronta" > "$PER_I_SERVIZI/$NOME_SERVIZI.sha256"
    SERVIZI_CAMBIATO=si
    echo "  ✔ certificato per gli altri moduli dello stack: registrato e pronto"
    echo "    Se il portale e' gia' installato, premi \"Aggiorna l'installazione\" nella sua pagina: deve prendere quello nuovo."
  else
    echo "  ✔ certificato per gli altri moduli dello stack: registrato, la copia e' gia' a posto"
  fi
  prova_il_certificato_dei_servizi
}

# Fa al TAK Server la prima domanda con il certificato dei moduli (servizi/prova-servizi.py) e dice com'e'
# andata. Non ferma l'installazione: il TAK Server e' acceso comunque; chi ne ha bisogno (il portale) ha la
# sua prova. Dopo un riavvio la prima risposta puo' farsi aspettare: la si aspetta qui.
prova_il_certificato_dei_servizi() {
  local esito parola uno due
  echo "  provo a entrare nel TAK Server con quel certificato (dopo un riavvio la prima risposta puo' farsi aspettare)..."
  esito=$(P="$PASS_CERT" python3 -I "$QUI_PER_I_SERVIZI/prova-servizi.py" "$FILES/$NOME_SERVIZI.pem" "$FILES/$NOME_SERVIZI.key" \
            "$FILES/ca.pem" "${TAKIT_PORTA_DEL_SERVER:-8443}" "${TAKIT_ATTESA_SERVIZI:-120}" 2>/dev/null | tail -n 1 | nascondi) || true
  read -r parola uno due <<< "$esito"
  case "${parola:-}" in
    PRONTO)
      echo "  ✔ il TAK Server risponde a quel certificato (versione ${due:-?}, risposta in ${uno:-?} secondi)" ;;
    RIFIUTATO)
      echo "! Il TAK Server non accetta il certificato per gli altri moduli (risposta $uno): il portale non potra' entrarci."
      echo "    Premi di nuovo \"Aggiorna l'installazione\"; se resta cosi', manda questo testo a chi cura lo stack." ;;
    MUTO)
      echo "! Il TAK Server riconosce il certificato per gli altri moduli, ma non ha risposto in $uno secondi."
      echo "    Se e' appena ripartito puo' bastare aspettare: premi di nuovo \"Aggiorna l'installazione\" tra qualche minuto."
      echo "    Se resta cosi', manda questo testo a chi cura lo stack." ;;
    *)
      echo "! Non riesco a entrare nel TAK Server con il certificato per gli altri moduli: ${esito#CHIUSO }."
      echo "    Se resta cosi' dopo un altro \"Aggiorna l'installazione\", manda questo testo a chi cura lo stack." ;;
  esac
  return 0
}
