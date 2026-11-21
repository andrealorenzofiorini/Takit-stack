#!/bin/sh
# Da' a ssh-keygen la password della chiave che si sta creando: ssh-keygen la chiede a questo programma (SSH_ASKPASS,
# con SSH_ASKPASS_REQUIRE=force) e lui la prende dall'ambiente. Cosi' non passa mai dalla riga di comando, che sul
# server vedono tutti. printf e' dentro la shell: non parte nessun altro programma.
printf '%s\n' "${TAKIT_FRASE_DELLA_CHIAVE:-}"
