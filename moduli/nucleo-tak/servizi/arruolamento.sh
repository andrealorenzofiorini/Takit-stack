# Il certificato pubblico per l'arruolamento (guida ufficiale, Appendice E, "Quick Connect").
# Da solo non fa nulla: lo legge chi lo include con "source", dopo comune.sh.
#
# L'ingresso ottiene da Let's Encrypt un certificato per il nome del server e lo rinnova da solo. Qui lo si
# mette nel deposito che il TAK Server usa sulla porta 8446, e solo li': mai nella voce <tls>, mai tra le
# autorita' di cui fidarsi. Cosi' un telefono si arruola senza dover ricevere prima nessun file.

# Il deposito lo scrive lo strumento di Java (keytool), che sul server non c'e': lo si prende da una delle
# immagini del TAK Server, in un contenitore che dura il tempo del comando, senza rete, che vede solo la
# cartella dei certificati. La password arriva dall'ambiente, non dalla riga di comando.
CONVERTI='
k=$(command -v keytool) || k="$(dirname "$(readlink -f "$(command -v java)")")/keytool"
exec "$k" -importkeystore -noprompt -srckeystore "/lavoro/$1.p12" -srcstoretype PKCS12 -srcstorepass:env P \
  -destkeystore "/lavoro/$1.jks.nuovo" -deststoretype JKS -deststorepass:env P
'

# Cerca il certificato dell'ingresso e, se e' nuovo, ne fa il deposito per la porta 8446.
# Lascia in LE_CAMBIATO "si" se ha cambiato qualcosa, e in LE_CRT il certificato dell'ingresso (vuoto se non c'e').
certificato_dell_arruolamento() {
  LE_CAMBIATO="" LE_CRT=""
  local radice="${TAKIT_CERTIFICATI_PUBBLICI:-}" crt="" chiave="" n
  for n in $(seq 1 "${TAKIT_ATTESA_CERTIFICATO:-18}"); do      # l'ingresso lo chiede quando parte: puo' servire un minuto
    crt=$(ls -t "$radice"/*/"$NOME_SERVER"/"$NOME_SERVER".crt 2>/dev/null | head -n 1 || true)   # il piu' recente
    [ -n "$crt" ] && break
    [ -d "$radice" ] || break
    sleep 5
  done
  chiave="${crt%.crt}.key"
  if [ -z "$crt" ] || [ ! -s "$chiave" ]; then
    echo "! Il certificato pubblico per $NOME_SERVER non c'e' ancora: l'arruolamento rapido dei dispositivi non funziona."
    if getent hosts "$NOME_SERVER" >/dev/null 2>&1; then
      echo "    Il nome esiste: di solito il certificato arriva entro un minuto. Premi di nuovo \"Aggiorna l'installazione\";"
      echo "    se continua a mancare, il motivo e' scritto nel registro dell'ingresso."
    else
      echo "    Il nome $NOME_SERVER non esiste: va aggiunto dove si gestisce il dominio, con lo stesso indirizzo"
      echo "    di questo server. Poi premi \"Aggiorna l'installazione\"."
    fi
    return 0
  fi
  LE_CRT=$crt
  local impronta; impronta=$(sha256sum "$crt" | cut -d' ' -f1)
  if [ -s "$FILES/$LE_NOME.jks" ] && [ "$(cat "$FILES/$LE_NOME.sha256" 2>/dev/null)" = "$impronta" ]; then
    echo "  ✔ certificato pubblico per $NOME_SERVER gia' a posto (vale fino al $(scadenza "$crt"))"
    return 0
  fi
  # dal certificato dell'ingresso a un deposito che Java sa leggere; la password passa dall'ambiente
  rm -f "$FILES/$LE_NOME.p12" "$FILES/$LE_NOME.jks.nuovo"
  if ! P="$PASS_CERT" openssl pkcs12 -export -in "$crt" -inkey "$chiave" -name letsencrypt -passout env:P \
       -out "$FILES/$LE_NOME.p12" 2>/dev/null; then
    echo "ERRORE: non riesco a leggere il certificato pubblico dell'ingresso."
    return 1
  fi
  local immagine=takit/takserver:corrente
  if "$D" image inspect takit/tak-ca:corrente >/dev/null 2>&1; then immagine=takit/tak-ca:corrente; fi
  if ! P="$PASS_CERT" "$D" run --rm --network none --user 0:0 --entrypoint /bin/bash -e P -v "$FILES:/lavoro" \
       "$immagine" -c "$CONVERTI" converti "$LE_NOME" > "$REGISTRI/certificato-pubblico.log" 2>&1 \
     || [ ! -s "$FILES/$LE_NOME.jks.nuovo" ]; then
    echo "ERRORE: non riesco a preparare il deposito del certificato pubblico. Ultime righe:"
    tail -n 8 "$REGISTRI/certificato-pubblico.log" | nascondi
    rm -f "$FILES/$LE_NOME.p12" "$FILES/$LE_NOME.jks.nuovo"
    return 1
  fi
  mv "$FILES/$LE_NOME.jks.nuovo" "$FILES/$LE_NOME.jks"
  rm -f "$FILES/$LE_NOME.p12"
  printf '%s\n' "$impronta" > "$FILES/$LE_NOME.sha256"
  LE_CAMBIATO=si
  echo "  ✔ certificato pubblico per $NOME_SERVER messo sulla porta dell'arruolamento (vale fino al $(scadenza "$crt"))"
}

# Scrive sul connettore 8446 il deposito del certificato pubblico, come nella guida. Solo se il deposito c'e'.
# Lascia in CONNETTORE_CAMBIATO "si" se ha cambiato la configurazione.
scrivi_il_connettore_dell_arruolamento() {
  CONNETTORE_CAMBIATO=""
  [ -s "$FILES/$LE_NOME.jks" ] || return 0
  local esito
  esito=$(PASS_CERT="$PASS_CERT" LE_NOME="$LE_NOME" python3 "$(dirname "${BASH_SOURCE[0]}")/connettore.py" "$APERTO/tak/CoreConfig.xml") \
    || { echo "$esito"; return 1; }
  if [ "$esito" = "cambiata" ]; then CONNETTORE_CAMBIATO=si; fi
  return 0
}
