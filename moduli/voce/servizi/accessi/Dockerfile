# L'immagine di "voce-accessi": Python con le tre librerie che servono, dai pacchetti di Ubuntu. Il programma non sta
# qui dentro (lo monta servizi/compose.yaml). La costruisce servizi/prepara.sh sul server.
#   zeroc-ice   per parlare con l'interfaccia di comando di Mumble (Ice)
#   ldap3       per leggere utenti e gruppi dall'elenco del login
#   cryptography per controllare i certificati TAK
FROM docker.io/library/ubuntu:24.04
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3-zeroc-ice zeroc-ice-slice python3-ldap3 python3-cryptography \
 && rm -rf /var/lib/apt/lists/*
