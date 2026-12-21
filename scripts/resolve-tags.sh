#!/usr/bin/env bash
# =====================================================================
#  Wybór wersji każdego typu aplikacji do testów integracyjnych i wdrożenia
#  + POBRANIE artefaktów (obrazów) z rejestru GHCR (punkt 3c polecenia).
#
#  Typ aplikacji zbudowany w tym przebiegu   -> nowa wersja ($VERSION)
#  Typ aplikacji bez zmian                    -> ostatnia wersja z gałęzi ($BRANCH_TAG, potem develop, main);
#                                                numer wersji odczytujemy z etykiety obrazu
#                                                org.opencontainers.image.version (tag gałęzi "pływa",
#                                                a wdrażamy zawsze konkretną, niezmienną wersję).
#  Wejście (env): REGISTRY, VERSION, BRANCH_TAG, CHANGED_MONOLITH/MICROSERVICES/WEB (true/false)
#  Wyjście: monolith=..., microservices=..., web=... do $GITHUB_OUTPUT + tabela w $GITHUB_STEP_SUMMARY
# =====================================================================
set -euo pipefail

resolve() {   # resolve <obraz> <zmieniony?>
  local image=$1 changed=$2 ref
  if [[ "$changed" == "true" ]]; then echo "$VERSION"; return; fi
  for ref in "$BRANCH_TAG" develop main; do
    if docker pull --quiet "$REGISTRY/$image:$ref" > /dev/null 2>&1; then
      docker inspect --format '{{ index .Config.Labels "org.opencontainers.image.version" }}' "$REGISTRY/$image:$ref"
      return
    fi
  done
  echo "BŁĄD: brak obrazu $image w rejestrze (ani $BRANCH_TAG, ani develop/main)" >&2
  return 1
}

declare -A TAG
TAG[monolith]=$(resolve monolith "$CHANGED_MONOLITH")
TAG[microservices]=$(resolve orders "$CHANGED_MICROSERVICES")
TAG[web]=$(resolve web "$CHANGED_WEB")

summary="### Artefakty pobrane z GHCR\n\n| obraz | wersja | źródło | digest |\n|---|---|---|---|\n"
pull() {     # pull <obraz> <typ aplikacji> <zmieniony?>
  local image=$1 comp=$2 changed=$3 ref="$REGISTRY/$1:${TAG[$2]}"
  docker pull --quiet "$ref" > /dev/null
  local digest; digest=$(docker inspect --format '{{ index .RepoDigests 0 }}' "$ref" | cut -d@ -f2)
  local src; [[ "$changed" == "true" ]] && src="zbudowany w tym przebiegu" || src="bez zmian (ostatnia wersja)"
  printf '%-14s %-26s %s\n' "$image" "${TAG[$comp]}" "${digest:0:19}"
  summary+="| $image | \`${TAG[$comp]}\` | $src | \`${digest:0:19}…\` |\n"
}
echo "==> docker pull z $REGISTRY"
pull monolith monolith "$CHANGED_MONOLITH"
for s in orders payments notifications; do pull "$s" microservices "$CHANGED_MICROSERVICES"; done
pull web web "$CHANGED_WEB"

{
  echo "monolith=${TAG[monolith]}"
  echo "microservices=${TAG[microservices]}"
  echo "web=${TAG[web]}"
} >> "${GITHUB_OUTPUT:-/dev/stdout}"
[[ -n "${GITHUB_STEP_SUMMARY:-}" ]] && printf "%b\n" "$summary" >> "$GITHUB_STEP_SUMMARY"
exit 0
