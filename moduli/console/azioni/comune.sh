# Pezzo comune alle azioni della console: da qui si sa dove sono lo stack e le estensioni.
# Lo legge chi lo include con "source"; da solo non fa nulla.
: "${TAKIT_RADICE:?manca TAKIT_RADICE: questo file va lanciato dalla console}"
: "${TAKIT_PROFILO:?manca TAKIT_PROFILO: questo file va lanciato dalla console}"
ESTENSIONI=()
IFS=':' read -r -a _cartelle <<< "${TAKIT_ESTENSIONI:-}"
for _c in "${_cartelle[@]}"; do
  [ -n "$_c" ] && ESTENSIONI+=(--estensione "$_c")
done
unset _cartelle _c
