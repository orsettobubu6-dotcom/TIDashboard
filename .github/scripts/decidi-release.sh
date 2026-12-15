#!/usr/bin/env bash
# Decide se questa esecuzione della CI deve pubblicare una release.
#
# Scrive in $GITHUB_OUTPUT:
#   versione=X.Y.Z   quella di tidashboard/metadata.txt
#   pubblica=si|no
#
# Da un tag: si pubblica, ma solo se il tag coincide con metadata.txt.
# Da main: si pubblica solo se per quella versione non esiste ne' la release
# ne' il tag. Un tag che esiste gia' NON si tocca, nemmeno se e' rimasto senza
# release: punterebbe a un altro commit, e la release porterebbe un pacchetto
# diverso dal sorgente che dichiara (e' il caso di v1.3.2 e v1.4.0).
set -euo pipefail

REPO="${GITHUB_REPOSITORY:?}"
META=$(sed -n 's/^version=//p' tidashboard/metadata.txt | tr -d '[:space:]')
TAG="v$META"
test -n "$META"

# 0 = esiste, 1 = 404. Qualsiasi altro guasto (rete, permessi) ferma tutto:
# scambiare "non ho potuto chiedere" per "non esiste" pubblicherebbe due volte.
esiste() {
    local uscita
    if uscita=$(gh api "$1" 2>&1); then
        return 0
    fi
    if grep -q 'HTTP 404' <<<"$uscita"; then
        return 1
    fi
    echo "::error::richiesta a $1 fallita: $uscita"
    exit 1
}

pubblica=no
if [[ "${GITHUB_REF:-}" == refs/tags/* ]]; then
    echo "tag=$GITHUB_REF_NAME metadata=$META"
    if [ "$GITHUB_REF_NAME" != "$TAG" ]; then
        echo "::error::il tag $GITHUB_REF_NAME non coincide con version=$META di metadata.txt"
        exit 1
    fi
    pubblica=si
elif esiste "repos/$REPO/releases/tags/$TAG"; then
    echo "::notice::la release $TAG esiste gia': niente da pubblicare"
elif esiste "repos/$REPO/git/ref/tags/$TAG"; then
    echo "::warning::il tag $TAG esiste gia' ma non ha una release: non si tocca. Per pubblicare alza version= in metadata.txt"
else
    echo "::notice::$TAG non e' ancora pubblicata: la release parte da ${GITHUB_SHA:-questo commit}"
    pubblica=si
fi

{
    echo "versione=$META"
    echo "pubblica=$pubblica"
} >> "${GITHUB_OUTPUT:-/dev/stdout}"
