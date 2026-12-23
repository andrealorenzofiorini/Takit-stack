#!/usr/bin/env bash
# Rapporto per l'assistenza: raccoglie in un file di testo lo stato del server e dei moduli (memoria,
# contenitori, prove dei collegamenti, ultime righe dei registri), da scaricare e mandare a chi cura lo stack.
# Non cambia nulla. Ogni comando ha un tempo massimo: un pezzo che non risponde non ferma il resto.
# Dal file vengono tolti tutti i valori del file dei segreti e quello che somiglia a una password.
# Lo lancia la console: il file va scritto in TAKIT_CONSEGNA.
set -uo pipefail
: "${TAKIT_RADICE:?questo file va lanciato dalla console}" "${TAKIT_DATI:?}" "${TAKIT_SEGRETI:?}" "${TAKIT_CONSEGNA:?}"
D=${TAKIT_DOCKER:-docker}
MODULI="$TAKIT_RADICE/moduli"
TAK="$TAKIT_DATI/nucleo-tak/pacchetto-aperto/tak"
SERVER_TAK=takit-nucleo-tak-server-1
PORTALE=takit-portale-web-1
umask 077
R="$TAKIT_CONSEGNA.parziale"
: > "$R"
trap 'rm -f "$R" "$R.fili" "$R.portale"' EXIT

sezione() { printf '\n\n======== %s\n' "$1" >> "$R"; echo "  raccolta: $1"; }
# titolo, secondi, comando...
prova() {
  local titolo=$1 secondi=$2 inizio=$SECONDS codice
  shift 2
  printf -- '\n--- %s\n' "$titolo" >> "$R"
  timeout "$secondi" "$@" < /dev/null 2>&1 | cut -c1-400 | tail -n 400 >> "$R"
  codice=${PIPESTATUS[0]}
  [ "$codice" -eq 0 ] || printf '(finito con codice %s dopo %s secondi%s)\n' "$codice" "$((SECONDS - inizio))" \
    "$([ "$codice" -eq 124 ] && echo ": tempo scaduto")" >> "$R"
}
contenitori() { "$D" ps -aq 2>/dev/null; }
segreto() { sed -n "s/^$1=//p" "$TAKIT_SEGRETI" 2>/dev/null | head -n 1; }

sezione "Quando e che cosa"
prova "ora" 5 date -Is
prova "versione dello stack" 10 git -C "$TAKIT_RADICE" log -1 --format='%h %cI %s'
prova "da quanto e' acceso il server, e quanto lavora" 5 uptime
# (10/12/2026) Un rapporto fatto un minuto dopo un riavvio: carico 10, login al 53%, TAK Server "CHIUSO" perche' non
# aveva ancora finito di partire. Niente di rotto, ma letto cosi' sembra un guasto. Se il server e' acceso da meno di
# dieci minuti lo si dice, qui e nel risultato del pulsante.
ACCESO_DA=${TAKIT_ACCESO_DA:-$(cut -d. -f1 /proc/uptime 2>/dev/null)}
case "$ACCESO_DA" in ''|*[!0-9]*) ACCESO_DA=999999 ;; esac
APPENA_PARTITO=""
if [ "$ACCESO_DA" -lt 600 ]; then
  APPENA_PARTITO="Il server e' acceso da $((ACCESO_DA / 60)) minuti: carico, memoria e risposte dei moduli sono ancora quelli dell'avvio (un modulo puo' risultare chiuso solo perche' non ha finito di partire). Per giudicare come lavora, ripetere il rapporto quando e' acceso da almeno dieci minuti."
  printf '\n--- ATTENZIONE: server appena partito\n%s\n' "$APPENA_PARTITO" >> "$R"
fi
prova "processori" 5 nproc

# Che cosa e' stato fatto dalla console negli ultimi tempi, e com'e' finito: cosi' chi legge il rapporto non deve
# chiedere "che cosa hai premuto, e che cosa ha risposto?" (l'idea e' quella di infra-TAK: "che cosa e' cambiato").
prova "le ultime operazioni della console, dalla piu' recente" 20 python3 -I -c '
import json, os, sys, time
try:
    lavoro = json.load(open(sys.argv[1], encoding="utf-8"))["lavoro"]
    cartella = os.path.join(lavoro, "pubblico", "esiti")
    nomi = sorted(os.listdir(cartella), reverse=True)[:14]
except (OSError, ValueError, KeyError, IndexError):
    nomi = []
for nome in nomi:
    try:
        e = json.load(open(os.path.join(cartella, nome), encoding="utf-8"))
    except (OSError, ValueError):
        continue
    chi = {"takit-di-notte": "lo stack, di notte", "takit-di-guardia": "lo stack, per ripristino"}.get(str(e.get("utente")), str(e.get("utente"))[:40])
    quando = time.strftime("%d/%m %H:%M", time.localtime(e.get("fine") or e.get("inizio") or 0))
    durata = (e.get("fine") or 0) - (e.get("inizio") or e.get("fine") or 0)
    print("%s  %s  %s  (%s, %d secondi)" % (quando, "riuscita" if e.get("codice") == 0 else "FALLITA", str(e.get("nome") or e.get("azione"))[:70], chi, durata))
    righe = str(e.get("uscita") or "").split("\n")
    breve = righe[max(i for i, r in enumerate(righe) if r.strip() == "== In breve") + 1:] if any(r.strip() == "== In breve" for r in righe) else righe[-3:]
    for r in [x for x in breve if x.strip()][:6]:
        print("      " + r[:220])
if not nomi:
    print("(nessuna operazione da mostrare)")
' "${TAKIT_IMPIANTO:-}"

# Che cosa e' cambiato sul server, non solo dalla console (alfa.33; l'idea di infra-TAK): aggiornamenti dello stack e
# del sistema, moduli installati, contenitori rifatti o ripartiti, accensioni del server, file di impostazione cambiati.
# Il 20/11 "dopo l'ultimo aggiornamento succede questo" si e' capito mettendo in fila proprio queste cose.
prova "che cosa e' cambiato sul server negli ultimi 7 giorni, dal piu' recente" 90 python3 -I -c '
import calendar, glob, gzip, json, os, re, subprocess, sys, time
impianto, docker = sys.argv[1], sys.argv[2]
try:
    imp = json.load(open(impianto, encoding="utf-8"))
except (OSError, ValueError):
    imp = {}
da, fatti = time.time() - 7 * 86400, []
def fatto(quando, testo):
    if quando and quando >= da:
        fatti.append((quando, testo[:200]))
def chiedi(*comando):
    try:
        return subprocess.run(comando, capture_output=True, text=True, errors="replace", timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
def ora(testo, utc=False):
    """Il primo orario scritto in una riga (AAAA-MM-GG HH:MM:SS, con T o spazio): in UTC, o nell ora del server."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})", testo or "")
    if not m:
        return 0
    t = time.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M:%S")
    return calendar.timegm(t) if utc else time.mktime(t)
# lo stack: ogni "git pull" lascia nel registro dei movimenti dove e quando è arrivato
for riga in chiedi("git", "-C", imp.get("radice") or "/opt/takit-stack", "log", "-g", "--date=unix",
                   "--format=%gd%x09%h%x09%gs%x09%s", "HEAD").splitlines()[:200]:
    pezzi = riga.split("\t")
    m = re.search(r"\{(\d+)\}", pezzi[0])
    if m and len(pezzi) >= 4:
        fatto(int(m.group(1)), "stack: %s - %s (%s)" % (pezzi[1], pezzi[3][:110], pezzi[2].split(":")[0][:20]))
# i moduli installati o aggiornati dalla console
try:
    installati = json.load(open(os.path.join(imp.get("lavoro") or "", "installati.json"), encoding="utf-8"))
except (OSError, ValueError):
    installati = {}
for modulo, voce in (installati.items() if isinstance(installati, dict) else []):
    if isinstance(voce, dict):
        fatto(int(voce.get("quando") or 0), "modulo %s: installato o aggiornato%s" % (modulo, "" if voce.get("acceso", True) else ", poi spento"))
# i contenitori: quando sono stati rifatti e quando sono ripartiti
nomi = chiedi(docker, "ps", "-a", "--format", "{{.Names}}").split()
if nomi:
    for riga in chiedi(docker, "inspect", "-f", "{{.Name}} {{.Created}} {{.State.StartedAt}}", *nomi[:60]).splitlines():
        pezzi = riga.split()
        if len(pezzi) == 3:
            nome, creato, partito = pezzi[0].lstrip("/"), ora(pezzi[1], True), ora(pezzi[2], True)
            fatto(creato, "contenitore %s: rifatto" % nome)
            if partito - creato > 60:
                fatto(partito, "contenitore %s: ripartito" % nome)
# i pacchetti del sistema (anche quelli che Ubuntu installa da solo di notte)
for nome in ("/var/log/apt/history.log.1.gz", "/var/log/apt/history.log"):
    try:
        testo = (gzip.open(nome, "rt", errors="replace") if nome.endswith(".gz") else open(nome, errors="replace")).read()
    except OSError:
        continue
    for blocco in testo.split("\n\n"):
        inizio = re.search(r"Start-Date: (\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})", blocco)
        if not inizio:
            continue
        quando = ora(inizio.group(1) + " " + inizio.group(2))     # history.log scrive l’ora del server
        for voce in ("Install", "Upgrade", "Remove", "Purge"):
            m = re.search(r"^" + voce + r": (.*)$", blocco, re.M)
            if m:
                pacchetti = [p.split(":")[0] for p in re.split(r"\),\s*", m.group(1)) if p.strip()]
                fatto(quando, "sistema, %s: %d pacchetti (%s%s)" % ({"Install": "installati", "Upgrade": "aggiornati", "Remove": "tolti", "Purge": "tolti"}[voce],
                      len(pacchetti), ", ".join(pacchetti[:6]), ", ..." if len(pacchetti) > 6 else ""))
# le accensioni del server (journalctl scrive l’ora del server)
for riga in chiedi("journalctl", "--list-boots", "--no-pager").splitlines():
    quando = ora(riga)
    if quando:
        fatto(quando, "server acceso")
# i file di impostazione cambiati (solo quando: mai il contenuto)
tak = os.path.join(imp.get("dati") or "", "nucleo-tak", "pacchetto-aperto", "tak")
file = [(impianto, "file dell’impianto"), (imp.get("segreti") or "", "file dei segreti (solo la data)"),
        (os.path.join(imp.get("motore") or "", "Caddyfile"), "impostazione dell’ingresso (Caddyfile)"),
        (os.path.join(tak, "CoreConfig.xml"), "impostazione del TAK Server (CoreConfig.xml)"),
        (os.path.join(tak, "certs", "files", "fed-truststore.jks"), "autorità della federazione (fed-truststore.jks)"),
        ("/etc/ssh/sshd_config", "impostazione di ssh"), ("/root/.ssh/authorized_keys", "chiavi per entrare nel server")]
file += [(f, "impostazione di ssh (" + os.path.basename(f) + ")") for f in glob.glob("/etc/ssh/sshd_config.d/*.conf")]
file += [(f, "blocco dei tentativi (" + os.path.basename(f) + ")") for f in glob.glob("/etc/fail2ban/jail.d/*")]
for percorso, nome in file:
    try:
        fatto(os.stat(percorso).st_mtime, "file cambiato: " + nome)
    except OSError:
        pass
for quando, testo in sorted(fatti, reverse=True)[:80]:
    print(time.strftime("%d/%m %H:%M %Z", time.localtime(quando)) + "  " + testo)
if not fatti:
    print("(nulla negli ultimi 7 giorni)")
' "${TAKIT_IMPIANTO:-}" "$D"

# (16/12/2026) Andrea usa il rapporto anche per un controllo generale (14/12 e 16/12), ma il rapporto non diceva che
# cosa vede la sorveglianza: dal rapporto del 16/12 non si capiva se l'avviso del codice dal telefono c'era ancora.
# Qui l'ultimo giro (salute.json): quello che non e' a posto, per intero, e quanti controlli sono a posto.
sezione "Sorveglianza"
prova "l'ultimo giro: quello che non e' a posto" 10 python3 -I -c '
import json, os, sys, time
def leggi(nome):
    try:
        v = json.load(open(os.path.join(lavoro, nome), encoding="utf-8"))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}
def quando(t):
    return time.strftime("%d/%m %H:%M UTC", time.gmtime(t))
try:
    lavoro = json.load(open(sys.argv[1], encoding="utf-8"))["lavoro"]
except (OSError, ValueError, KeyError, TypeError):
    lavoro = ""
s = leggi("salute.json")
try:
    fatto = int(s.get("quando") or 0)
except (TypeError, ValueError):
    fatto = 0
if not fatto:
    print("(nessun giro di sorveglianza registrato)")
    raise SystemExit(0)
print("ultimo giro: %s, %d minuti prima del rapporto" % (quando(fatto), max(0, int(time.time() - fatto) // 60)))
moduli = [x for x in (s.get("moduli") or {}).values() if isinstance(x, dict)] if isinstance(s.get("moduli"), dict) else []
server = [x for x in (s.get("server") or []) if isinstance(x, dict)] if isinstance(s.get("server"), list) else []
for x in moduli:
    if x.get("tipo") == "errore":
        da = int(x.get("da") or 0) if str(x.get("da") or "").isdigit() else 0
        print("! modulo %s: %s%s" % (str(x.get("nome"))[:60], str(x.get("testo"))[:300], " (dal %s)" % quando(da) if da else ""))
for x in server:
    if x.get("tipo") in ("avviso", "errore"):
        print("! %s: %s" % (str(x.get("nome"))[:80], str(x.get("testo"))[:400]))
non_misurati = [str(x.get("nome"))[:60] for x in moduli + server if x.get("tipo") not in ("ok", "avviso", "errore")]
if non_misurati:
    print("non misurati: " + ", ".join(non_misurati))
print("moduli a posto: %d su %d; controlli del server a posto: %d su %d" % (
    len([x for x in moduli if x.get("tipo") == "ok"]), len(moduli), len([x for x in server if x.get("tipo") == "ok"]), len(server)))
try:
    pausa = int(leggi("pausa-avvisi.json").get("fino") or 0)
except (TypeError, ValueError):
    pausa = 0
if pausa > time.time():
    print("avvisi per posta in pausa fino alle " + quando(pausa))
if s.get("ultimo_avviso"):
    print("avviso per posta di quel giro: " + str(s["ultimo_avviso"])[:200])
' "${TAKIT_IMPIANTO:-}"

sezione "Memoria e disco"
prova "memoria (MB)" 5 free -m
prova "i processi che ne usano di piu' (KB)" 10 bash -c 'ps -eo rss,pid,etime,comm --sort=-rss | head -n 16'
prova "processi fermati dal sistema per mancanza di memoria (ultimi due giorni)" 30 bash -c \
  '(journalctl -k --since "-48 hours" --no-pager 2>/dev/null || dmesg -T 2>/dev/null) | grep -i -E "out of memory|oom-kill|killed process" | tail -n 30; echo "(fine elenco)"'
prova "disco" 10 df -h / "$TAKIT_DATI"

sezione "Contenitori"
prova "stato" 20 "$D" ps -a --format 'table {{.Names}}\t{{.Status}}'
prova "riavvii, memoria, indirizzi" 30 bash -c '
  for c in $("$0" ps -aq); do
    "$0" inspect -f "{{.Name}} riavvii={{.RestartCount}} fermato-per-memoria={{.State.OOMKilled}} partito={{.State.StartedAt}} indirizzo={{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}" "$c"
  done | sed -E "s/indirizzo=(invalid IP)? *$/indirizzo=nessuno (rete del server, o contenitore fermo)/"' "$D"
prova "consumo" 40 "$D" stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'

sezione "Login (Authentik)"
prova "la sua pagina di salute, da questo server" 40 python3 -I -c '
import time, urllib.error, urllib.request
for percorso in ("/-/health/live/", "/-/health/ready/"):
    inizio = time.monotonic()
    try:
        with urllib.request.urlopen("http://127.0.0.1:9000" + percorso, timeout=15) as r:
            esito = str(r.status)
    except urllib.error.HTTPError as e:
        esito = str(e.code)
    except Exception as e:
        esito = "non risponde (" + type(e).__name__ + ")"
    print(f"{percorso}: {esito} in {time.monotonic() - inizio:.1f} secondi")
'
if [ -f "$MODULI/identita/azioni/controlla-elenco.sh" ]; then
  prova "l'elenco di utenti e gruppi, con le domande del TAK Server" 90 bash -c \
    'inizio=$SECONDS; bash "$0"; echo "(in $((SECONDS - inizio)) secondi)"' "$MODULI/identita/azioni/controlla-elenco.sh"
fi
prova "registro dell'elenco (ultime righe)" 20 "$D" logs --tail 40 takit-identita-ldap-1
prova "registro del login: errori e avvisi recenti" 30 bash -c \
  '"$0" logs --tail 600 takit-identita-server-1 2>&1 | grep -i -E "error|exception|critical|timeout|killed|\"status\": ?5" \
     | awk "/FlowNonApplicableException/ && /takit-elenco-accesso/ {n++; next} {r[++k]=\$0}
            END {for (i = (k > 40 ? k - 39 : 1); i <= k; i++) print r[i]
                 print \"(fine elenco\" (n ? \"; tolti \" n \" avvisi attesi: ogni cinque minuti l avamposto prova il flusso dell elenco senza presentarsi, e il flusso riservato agli avamposti lo rifiuta. I controlli veri passano)\" : \")\")}"' "$D"
prova "registro del login: ultime righe" 20 "$D" logs --tail 15 takit-identita-server-1
prova "registro del lavoratore del login: errori e avvisi recenti" 30 bash -c \
  '"$0" logs --tail 600 takit-identita-worker-1 2>&1 | grep -i -E "error|exception|critical|timeout|killed" | tail -n 30; echo "(fine elenco)"' "$D"
# (23/12/2026) Le email del login non partivano perche' da dentro il contenitore il nome del fornitore non si trovava, e
# il rapporto non diceva quali DNS si usano: qui si vede da dove passa la domanda, e chi risponde.
prova "email del login: i DNS del server" 10 bash -c \
  'grep -hE "^(nameserver|search|options)" /etc/resolv.conf; echo "(dietro systemd-resolved:)"; grep -hE "^nameserver" /run/systemd/resolve/resolv.conf || echo "non in uso"'
prova "email del login: i DNS del suo contenitore" 15 "$D" exec takit-identita-worker-1 cat /etc/resolv.conf
if [ -n "${TAKIT_POSTA_SERVER:-}" ]; then
  prova "email del login: il fornitore di posta, cercato dal server" 20 getent ahosts "$TAKIT_POSTA_SERVER"
  prova "email del login: il fornitore di posta, cercato dal login" 20 "$D" exec takit-identita-worker-1 getent ahosts "$TAKIT_POSTA_SERVER"
fi

sezione "TAK Server, chiamato da questo server con il certificato dei moduli"
if [ -f "$MODULI/nucleo-tak/servizi/prova-servizi.py" ] && [ -s "$TAK/certs/files/takit-servizi.pem" ]; then
  nome="takserver.${TAKIT_DOMINIO:-}"
  for variante in "come sempre|" "presentando il nome|TAKIT_PROVA_NOME=$nome" "con le intestazioni del portale|TAKIT_PROVA_COME_NODE=1" \
                  "nome e intestazioni del portale|TAKIT_PROVA_NOME=$nome TAKIT_PROVA_COME_NODE=1"; do
    # shellcheck disable=SC2086
    P=$(segreto TAK_CERT_PASSWORD) prova "${variante%%|*}" 45 env ${variante#*|} python3 -I "$MODULI/nucleo-tak/servizi/prova-servizi.py" \
      "$TAK/certs/files/takit-servizi.pem" "$TAK/certs/files/takit-servizi.key" "$TAK/certs/files/ca.pem" 8443 30
  done
else
  printf 'il certificato dei moduli non c e ancora\n' >> "$R"
fi

fili_del_tak_server() {
  # I fili del TAK Server: se una domanda resta senza risposta, qui si vede su che cosa e' ferma.
  # Con gli attrezzi di Java (jcmd, jstack) se nel contenitore ci sono; altrimenti chiedendo a ogni programma
  # Java di scrivere da solo l'elenco dei suoi fili (il segnale QUIT: per Java vuol dire solo questo, non lo
  # ferma), e andando poi a prenderlo dove l'ha scritto. Si tocca solo cio' che e' davvero un programma Java.
  : > "$R.fili"
  timeout 150 "$D" exec "$SERVER_TAK" bash -c '
    J=""
    for c in jcmd jstack; do if command -v "$c" >/dev/null 2>&1; then J=$c; break; fi; done
    [ -n "$J" ] || J=$(find / -maxdepth 7 \( -name jcmd -o -name jstack \) -type f 2>/dev/null | head -n 1)
    for p in /proc/[0-9]*; do
      n=${p#/proc/}
      case "$(readlink "$p/exe" 2>/dev/null)" in */java) ;; *) continue ;; esac
      quale=$(tr "\0" " " < "$p/cmdline" 2>/dev/null | grep -o -E "spring\.profiles\.active=[A-Za-z,_-]+" | head -n 1)
      if [ -n "$J" ]; then
        echo "@@@ PROCESSO $n $quale"
        case "$J" in *jcmd) "$J" "$n" Thread.print 2>&1 ;; *) "$J" "$n" 2>&1 ;; esac
      else
        kill -3 "$n" 2>/dev/null && echo "@@@ SEGNALE $n $quale"
      fi
    done' > "$R.fili" 2>&1 < /dev/null || echo "(l'elenco dei fili non e' riuscito o non ha finito in tempo)" >> "$R.fili"
  if grep -q "^@@@ SEGNALE" "$R.fili" 2>/dev/null; then
    sleep 4      # il tempo di scriverlo
    {
      echo "@@@ PROCESSO (dal registro del contenitore)"
      timeout 30 "$D" logs --since 40s "$SERVER_TAK" 2>&1
      for f in "$TAK"/logs/*; do
        [ -f "$f" ] && [ -n "$(find "$f" -mmin -2 2>/dev/null)" ] || continue
        if tail -c 3000000 "$f" | grep -q "Full thread dump"; then
          echo "@@@ PROCESSO (dal file $(basename "$f"))"
          tail -c 3000000 "$f" | python3 -I -c 'import sys; t = sys.stdin.read(); print(t[t.rfind("Full thread dump"):])' 2>/dev/null
        fi
      done
    } >> "$R.fili" 2>&1
  fi
}

sezione "TAK Server, chiamato da dentro il contenitore del portale"
# Le domande partono, e mentre il portale aspetta la risposta alla prima si guarda che cosa sta facendo il
# TAK Server: se e' fermo su qualcosa, e' in quel momento che si vede.
if [ -f "$MODULI/portale/servizi/diagnosi-tak.js" ]; then
  ( timeout 280 "$D" exec -i "$PORTALE" node - < "$MODULI/portale/servizi/diagnosi-tak.js" > "$R.portale" 2>&1
    codice=$?; [ "$codice" -eq 0 ] || echo "(finito con codice $codice)" >> "$R.portale" ) < /dev/null &
  sleep "${TAKIT_RAPPORTO_ATTESA:-12}"
  fili_del_tak_server
  wait
  printf -- '\n--- la stessa domanda in piu modi\n' >> "$R"
  cut -c1-400 "$R.portale" | tail -n 60 >> "$R"
else
  fili_del_tak_server
fi

sezione "TAK Server: che cosa sta facendo"
prova "configurazione: da dove legge utenti e gruppi" 10 bash -c 'grep -n -E "<auth|<ldap|<connector " "$0" | cut -c1-900' "$TAK/CoreConfig.xml"
# (10/12/2026) Ogni quanto il TAK Server rilegge i gruppi dall'elenco lo dice updateinterval, qui sopra. Lo stack
# scrive 60 pensando ai secondi; infra-TAK sostiene che siano millesimi di secondo (e allora il TAK Server chiede
# all'elenco a ogni domanda). Chi ha ragione lo dice il TAK Server stesso, nello schema del suo file di
# impostazione: se ne riportano le righe su quell'impostazione, e nient'altro. Si legge e basta.
prova "che cosa dice il TAK Server di updateinterval (dal suo schema, CoreConfig.xsd)" 10 bash -c '
  [ -f "$0" ] || { echo "schema non trovato ($(basename "$0")) accanto alla configurazione del TAK Server"; exit 0; }
  grep -n -A8 "name=\"updateinterval\"" "$0" | cut -c1-300 | head -n 40
  grep -q "name=\"updateinterval\"" "$0" || echo "nello schema non c e updateinterval"' "$TAK/CoreConfig.xsd"
prova "i suoi programmi" 30 "$D" exec "$SERVER_TAK" bash -c '
  for p in /proc/[0-9]*; do
    riga=$(tr "\0" " " < "$p/cmdline" 2>/dev/null | cut -c1-900)
    case "$riga" in *java*) ;; *) continue ;; esac
    echo "processo ${p#/proc/}: $(printf "%s" "$riga" | grep -o -E "spring\.profiles\.active=[A-Za-z,_-]+|-Xmx[0-9a-zA-Z]+|[A-Za-z-]+\.(war|jar)" | tr "\n" " ")"
  done'
printf -- '\n--- i fili fermi sull elenco del login, sui certificati o sulla porta 8443 (presi mentre il portale aspettava)\n' >> "$R"
python3 -I - "$R.fili" >> "$R" 2>&1 <<'PY'
import re, sys
testo = open(sys.argv[1], encoding="utf-8", errors="replace").read()
if "@@@ SEGNALE" in testo:
    print("nel contenitore non ci sono jcmd ne' jstack: l'elenco e' stato chiesto ai programmi stessi ("
          + ", ".join(r.split(" ", 2)[2].strip() or "?" for r in testo.split("\n") if r.startswith("@@@ SEGNALE")) + ")")
if "Full thread dump" not in testo:
    print("nessun elenco dei fili trovato: " + testo.strip()[:600])
    sys.exit(0)
INTERESSANTI = re.compile(r"jndi|Ldap|X509Authenticator|RevokedException|takCertRepository|http-nio-8443", re.I)
for pezzo in testo.split("@@@ PROCESSO ")[1:]:
    testa, _, corpo = pezzo.partition("\n")
    if "Full thread dump" not in corpo:
        continue
    corpo = corpo[corpo.rfind("Full thread dump"):]
    fili = [f for f in re.split(r"\n\s*\n", corpo) if f.strip().startswith('"')]
    stati = {}
    for f in fili:
        m = re.search(r"java\.lang\.Thread\.State: (\w+)", f)
        stati[m.group(1) if m else "?"] = stati.get(m.group(1) if m else "?", 0) + 1
    print(f"processo {testa.strip()}: {len(fili)} fili, per stato {stati}")
    if not fili:
        print("   " + corpo.strip()[:500].replace("\n", "\n   "))
    scelti = [f for f in fili if INTERESSANTI.search(f)]
    # prima quelli che non stanno semplicemente aspettando lavoro
    scelti.sort(key=lambda f: ("jndi" not in f and "Ldap" not in f, "ThreadPoolExecutor.getTask" in f or "TaskQueue.poll" in f or "TaskQueue.take" in f))
    for f in scelti[:14]:
        righe = f.strip().split("\n")
        print("\n" + "\n".join(r[:230] for r in righe[:38]) + ("\n   ..." if len(righe) > 38 else ""))
    if len(scelti) > 14:
        print(f"\n(e altri {len(scelti) - 14} fili simili)")
PY
# (14/12/2026) Sulla porta dei telefoni (8089), aperta su internet, arrivano di continuo collegamenti di programmi che
# esplorano la rete: il TAK Server li respinge perche' non hanno un certificato valido, e ognuno lascia una riga di
# errore. Nel rapporto di takit lab del 14/12 erano 40 righe su 45 e coprivano le altre. Qui si contano per indirizzo:
# un telefono dell'organizzazione nell'elenco avrebbe un problema di certificato. Le altre righe restano com'erano.
# (16/12/2026) Nel rapporto del 16/12 restavano 19 righe su 21 della stessa specie: "Connection reset by peer", cioe'
# chi chiama chiude prima di presentare un certificato. Ora conta ogni riga in cui il TAK Server non ha verificato un
# certificato ("Certificate error: peer not verified"), qualunque sia la causa. Un telefono che presenta il suo
# certificato scrive invece "Peer certificate Subject DN", e quelle righe restano.
REGISTRO_TAK=$(cat <<'PY'
import collections, re, sys
modo, percorso = sys.argv[1], sys.argv[2]
try:
    with open(percorso, encoding="utf-8", errors="replace") as f:
        righe = f.read().splitlines()[-4000:]
except OSError as e:
    print("illeggibile: " + (e.strerror or str(e)))
    raise SystemExit(0)
senza_certificato = re.compile(r"Certificate error: peer not ver")       # anche tagliata a 400 caratteri
indirizzo = re.compile(r"Remote address: ([0-9A-Fa-f.:]+)")
respinti, altre = collections.Counter(), []
for riga in righe:
    if senza_certificato.search(riga) and "Peer certificate Subject DN" not in riga:
        m = indirizzo.search(riga)
        respinti[m.group(1) if m else "?"] += 1
    else:
        altre.append(riga)
if modo == "errori":
    altre = [r for r in altre if re.search(r"error|exception|warn|ldap|refused|timed out", r, re.I)][-45:]
else:
    altre = altre[-25:]
for riga in altre:
    print(riga)
if respinti:
    elenco = ", ".join(f"{a} ({n})" for a, n in respinti.most_common(8))
    if len(respinti) > 8:
        elenco += f" e altri {len(respinti) - 8}"
    print(f"(tolte {sum(respinti.values())} righe di collegamenti senza un certificato valido, respinti o interrotti, "
          f"da {len(respinti)} indirizzi: {elenco}. Su una porta aperta su internet sono normali; se in questo elenco "
          "c'e' un telefono dell'organizzazione, non e' riuscito a presentare il suo certificato)")
if modo == "errori":
    print("(fine elenco)")
PY
)
for registro in takserver-api.log takserver-messaging.log takserver-config.log; do
  if [ -s "$TAK/logs/$registro" ]; then
    prova "$registro: errori e avvisi recenti" 30 python3 -I -c "$REGISTRO_TAK" errori "$TAK/logs/$registro"
    prova "$registro: ultime righe" 20 python3 -I -c "$REGISTRO_TAK" ultime "$TAK/logs/$registro"
  fi
done
prova "i suoi registri" 10 bash -c 'ls -la --time-style=long-iso "$0" | cut -c1-160' "$TAK/logs"
prova "registro del contenitore (ultime righe)" 20 "$D" logs --tail 25 "$SERVER_TAK"
# Il database del TAK Server (dalla alfa.52). Il suo contenitore parte con uno script che lancia PostgreSQL e poi resta
# acceso anche se PostgreSQL non parte: "acceso" non vuol dire "risponde". Laboratorio, 26/11/2026: dopo un riavvio di
# tutti i contenitori era acceso con 3 MB di memoria e nessuno dentro, e nel rapporto non c'era il suo registro.
DB_TAK=takit-nucleo-tak-db-1
prova "database del TAK Server: risponde?" 20 "$D" exec "$DB_TAK" pg_isready -U postgres
prova "database del TAK Server: i programmi dentro il contenitore" 20 "$D" top "$DB_TAK" -eo pid,etimes,rss,args
# Dalla alfa.53. Il motivo per cui PostgreSQL non parte non e' nel registro del contenitore ("Future log output will
# appear in directory log"): e' nel suo registro, dentro la cartella dei dati. Insieme: dove sta davvero la cartella dei
# dati (deve essere nel volume, se no un contenitore rifatto la perde) e i file "sono acceso" rimasti da un arresto.
prova "database del TAK Server: dove tiene i dati, e che cosa e' montato" 30 bash -c '
  "$0" inspect -f "{{range .Mounts}}{{.Type}} {{.Name}} {{.Source}} -> {{.Destination}}{{println}}{{end}}" "$1"
  "$0" exec "$1" sh -c "echo PGDATA=\$PGDATA; psql -U postgres -AXqtc \"show data_directory\" 2>&1 | head -n 2; df -h \$PGDATA 2>&1 | tail -n 1"' "$D" "$DB_TAK"
prova "database del TAK Server: i file rimasti da un arresto (postmaster.pid, .lock)" 20 "$D" exec "$DB_TAK" sh -c '
  for f in "$PGDATA/postmaster.pid" /run/postgresql/.s.PGSQL.*.lock /var/run/postgresql/.s.PGSQL.*.lock /tmp/.s.PGSQL.*.lock; do
    [ -e "$f" ] && { ls -la --time-style=long-iso "$f"; echo "   numero scritto dentro: $(head -n 1 "$f")"; }
  done; echo "(fine elenco)"'
# Dalla alfa.54: il motivo di una partenza fallita e' una riga FATAL, e il registro di PostgreSQL e' uno per giorno
# della settimana (quello di oggi puo' non averla). E il diario: quanto occupa e se l'archivio fallisce.
prova "database del TAK Server: le ultime righe FATAL o PANIC di tutti i registri di PostgreSQL" 30 "$D" exec "$DB_TAK" sh -c '
  for f in $(ls -tr "$PGDATA"/log/* 2>/dev/null); do grep -H -E "FATAL|PANIC" "$f" | grep -v "terminating connection due to administrator command"; done | tail -n 25
  echo "(fine elenco)"'
prova "database del TAK Server: il diario (pg_wal) e il suo archivio" 30 "$D" exec "$DB_TAK" psql -U postgres -d postgres -AXqtc \
  "SELECT 'file nel diario: ' || count(*) || ', MB: ' || (COALESCE(sum(size),0)/1048576)::bigint FROM pg_ls_waldir()
   UNION ALL SELECT 'archive_mode=' || current_setting('archive_mode') || '  archive_command=' || current_setting('archive_command')
   UNION ALL SELECT 'archiviati: ' || archived_count || ' (ultimo ' || COALESCE(last_archived_time::text,'mai') || '), falliti: ' || failed_count || ' (ultimo ' || COALESCE(last_failed_time::text,'mai') || ')' FROM pg_stat_archiver"
prova "database del TAK Server: il registro di PostgreSQL (ultime righe)" 30 "$D" exec "$DB_TAK" sh -c '
  ls -la --time-style=long-iso "$PGDATA/log" 2>&1 | tail -n 8
  f=$(ls -t "$PGDATA"/log/* 2>/dev/null | head -n 1); [ -n "$f" ] || { echo "nessun registro in $PGDATA/log"; exit 0; }
  echo "== $f (senza le righe dell archivio del diario che fallisce: $(grep -c "archive command failed" "$f"))"
  grep -v -E "archive command failed|The failed archive command was|archivedir|failed too many times" "$f" | tail -n 70'
# Quando PostgreSQL non parte lo script scrive due righe ogni due secondi ("postgres server is not ready", "no response"):
# si contano e si tolgono, altrimenti in mezz'ora coprono il motivo. Due giorni di registro, con l'ora di ogni riga.
prova "database del TAK Server: quante volte ha scritto che PostgreSQL non e' pronto (ultime 48 ore)" 40 bash -c \
  '"$0" logs --since 48h "$1" 2>&1 | grep -c -E "not ready|no response" || true' "$D" "$DB_TAK"
prova "database del TAK Server: registro, errori e avvii (ultime 48 ore)" 40 bash -c \
  '"$0" logs --since 48h --timestamps "$1" 2>&1 | grep -v -E "not ready|no response" | grep -i -E "fatal|panic|error|could not|lock file|recovery|shut ?down|starting|ready to accept|invalid|denied|no space|terminat|abort" | tail -n 50; echo "(fine elenco)"' "$D" "$DB_TAK"
prova "database del TAK Server: registro, ultime righe" 40 bash -c \
  'tutte=$("$0" logs --since 48h --timestamps "$1" 2>&1); codice=$?
   righe=$(printf "%s\n" "$tutte" | grep -v -E "not ready|no response" | tail -n 50)
   if [ -n "$righe" ]; then printf "%s\n" "$righe"; elif [ "$codice" = 0 ]; then echo "(nessuna riga nelle ultime 48 ore)"; fi
   exit "$codice"' "$D" "$DB_TAK"
# l'aggiornamento del pacchetto (azioni/pacchetto.py, dalla alfa.27): un lavoro interrotto, il pacchetto di prima tenuto
# per tornare indietro, e i registri di un tentativo non riuscito, che restano nella cartella lasciata
NT="$TAKIT_DATI/nucleo-tak"
[ -e "$NT/aggiornamento.json" ] && prova "aggiornamento del pacchetto INTERROTTO (il suo diario)" 5 cat "$NT/aggiornamento.json"
[ -e "$NT/prima/prima.json" ] && prova "punto di ritorno (pacchetto di prima, tenuto per tornare indietro)" 5 cat "$NT/prima/prima.json"
[ -e "$NT/tentativo/prima.json" ] && prova "copia di sicurezza dell'aggiornamento in corso o interrotto" 5 cat "$NT/tentativo/prima.json"
for registro in takserver-messaging.log takserver-api.log; do
  if [ -s "$NT/pacchetto-tolto/tak/logs/$registro" ]; then
    prova "tentativo non riuscito ($(cat "$NT/pacchetto-tolto/.pacchetto" 2>/dev/null)), $registro: errori" 30 bash -c \
      'grep -i -E "error|exception|fatal|refused" "$0" | tail -n 45; echo "(fine elenco)"' "$NT/pacchetto-tolto/tak/logs/$registro"
  fi
done
for registro in "$NT"/costruzione/*-aggiornamento.log; do
  [ -s "$registro" ] && prova "costruzione dell'ultimo aggiornamento, $(basename "$registro"): ultime righe" 10 tail -n 20 "$registro"
done

sezione "Portale e ingresso"
prova "registro del portale (ultime righe)" 20 "$D" logs --tail 60 "$PORTALE"
prova "registro del lavoratore del portale (ultime righe)" 20 "$D" logs --tail 40 takit-portale-lavoratore-1
prova "registro dell'ingresso (ultime righe)" 20 "$D" logs --tail 15 takit-ingresso-1

# (14/12/2026) Fino alla 2.6.1 il rapporto non diceva nulla dell'Hub di ICARO (rapporto di takit lab del 14/12). Se e'
# installato: il controllo del suo pulsante "Controlla l'Hub di ICARO", che non cambia nulla, e gli errori recenti dei
# suoi contenitori. I registri completi sono nella "Diagnosi per il gestore di ICARO", che va al gestore.
HUB_ICARO=$("$D" ps -a --format '{{.Names}}' 2>/dev/null | grep '^takit-hub-icaro-' | sort)
# (16/12/2026) Nel rapporto del 16/12 l'elenco del lavoratore aveva 16 righe di lavori riusciti, scelte perche'
# contengono la parola "error" ('"error": null', "'errors': []"), e le barre di avanzamento dei download (righe
# riscritte con "\r"); quello delle pagine, 25 righe uguali di carte che non ci sono. Qui: i campi di errore vuoti non
# contano, ogni pezzo riscritto con "\r" e' una riga (con l'ora della sua riga), e i file che mancano si contano.
REGISTRO_HUB=$(cat <<'PY'
import collections, re, sys
guaio = re.compile(r"error|exception|warn|denied|fatal|panic|killed|refused|timed? ?out", re.I)
vuoto = re.compile(r"""["']errors?["']\s*:\s*(null|None|0|\[\]|""|'')(?![\w.])""")
mancante = re.compile(r'open\(\) "([^"]+)" failed \(2: No such file or directory\)')
ora = re.compile(r"^\d{4}-\d{2}-\d{2}T[0-9:.]+Z ")
mancanti, scelte = collections.Counter(), []
for fila in sys.stdin.read().split("\n"):
    inizio = ora.match(fila)
    for n, pezzo in enumerate(fila.split("\r")):
        riga = pezzo if n == 0 or not inizio or ora.match(pezzo) else inizio.group(0) + pezzo.strip()
        m = mancante.search(riga)
        if m:
            mancanti[m.group(1)] += 1
        elif guaio.search(vuoto.sub("", riga)):
            scelte.append(riga.rstrip()[:400])
for riga in scelte[-25:]:
    print(riga)
if mancanti:
    elenco = ", ".join(f"{f} ({n})" for f, n in mancanti.most_common(6))
    if len(mancanti) > 6:
        elenco += f" e altri {len(mancanti) - 6}"
    print(f"(tolte {sum(mancanti.values())} righe di file chiesti alle pagine che non ci sono: {elenco})")
print("(fine elenco)")
PY
)
if [ -n "$HUB_ICARO" ]; then
  sezione "Hub di ICARO"
  if [ -f "$MODULI/hub-icaro/azioni/controlla.sh" ]; then
    # la pagina e' quella del modulo Sistema, che lancia il rapporto: al controllo dell'Hub non va passata
    prova "il risultato di \"Controlla l'Hub di ICARO\"" 120 env -u TAKIT_PAGINA TAKIT_MODULO=hub-icaro \
      bash "$MODULI/hub-icaro/azioni/controlla.sh"
  fi
  for contenitore in $HUB_ICARO; do
    prova "$contenitore: errori e avvisi (ultime 24 ore)" 30 bash -c \
      '"$0" logs --since 24h --timestamps "$1" 2>&1 | python3 -I -c "$2"' "$D" "$contenitore" "$REGISTRO_HUB"
  done
fi

# Via tutto quello che e' segreto: i valori del file dei segreti e cio' che somiglia a una password o a una chiave.
if ! python3 -I - "$R" "$TAKIT_SEGRETI" "$TAKIT_CONSEGNA" <<'PY'
import re, sys
testo = open(sys.argv[1], encoding="utf-8", errors="replace").read()
segreti = []
try:
    for riga in open(sys.argv[2], encoding="utf-8", errors="replace"):
        nome, uguale, valore = riga.rstrip("\n").partition("=")
        if uguale and len(valore) >= 6:
            segreti.append(valore)
except OSError:
    pass
for valore in sorted(segreti, key=len, reverse=True):
    testo = testo.replace(valore, "•••")
# "pass" da solo conta quando finisce li' (pass=, db_pass:, keystorePass=), non dentro una parola italiana: fino alla
# alfa.54 il rapporto diceva "Collaudo passato: ••• moduli rispondono".
testo = re.sub(r'(?i)((?:pass(?:word|phrase|wd|code|key)\w*|pass(?![a-z])\w*|credential\w*|secret\w*|token\w*)\s*[=:]\s*)("[^"\n]*"|\'[^\'\n]*\'|[^\s,;&]+)', r"\1•••", testo)
testo = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{8,}", r"\1•••", testo)
# dal registro di un database: "PASSWORD 'md5...'" e le impronte md5 delle password di PostgreSQL
testo = re.sub(r"(?i)(password\s+)'[^'\n]*'", r"\1•••", testo)
testo = re.sub(r"\bmd5[0-9a-f]{32}\b", "•••", testo)
testo = re.sub(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", "••• chiave tolta •••", testo, flags=re.S)
with open(sys.argv[3], "w", encoding="utf-8") as f:
    f.write("Rapporto per l'assistenza di takit-stack. Password, chiavi e segreti sono stati tolti (•••).\n"
            "Dentro ci sono nomi di utenti, indirizzi e righe dei registri di questo server.\n" + testo)
PY
then
  echo "ERRORE: impossibile preparare il rapporto."
  rm -f "$TAKIT_CONSEGNA"
  exit 1
fi
chmod 600 "$TAKIT_CONSEGNA"
echo "== In breve"
echo "✔ Rapporto pronto ($(wc -l < "$TAKIT_CONSEGNA") righe): scaricarlo e inviarlo ai manutentori dello stack."
[ -z "$APPENA_PARTITO" ] || echo "! $APPENA_PARTITO"
echo "  Password, chiavi e segreti sono stati tolti. Restano nomi di utenti, indirizzi e righe dei registri."
