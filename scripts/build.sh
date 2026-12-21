#!/usr/bin/env bash
# =====================================================================
#  Lokalny build WSZYSTKICH artefaktów – to samo, co pipeline robi w jobie "build".
#
#    ./scripts/build.sh               -> wersja <VERSION>-local
#    ./scripts/build.sh 1.2.0         -> wersja 1.2.0
#    PUSH=1 ./scripts/build.sh 1.2.0  -> dodatkowo docker push do GHCR (wymaga docker login ghcr.io)
#
#  Artefakty:
#    obrazy  ghcr.io/k0l9/devops-lab10-cicd/{monolith,orders,payments,notifications,web}:<wersja>
#    paczka  dist/web-dist-<wersja>.tar.gz  (statyczny frontend – do GitHub Release)
# =====================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION=${1:-"$(cat VERSION)-local"}
SHA=$(git rev-parse HEAD 2>/dev/null || echo local)
REG=${REGISTRY:-ghcr.io/k0l9/devops-lab10-cicd}

build() {   # build <obraz> <katalog> [dodatkowe argumenty docker build]
  local name=$1 context=$2; shift 2
  echo "==> build $REG/$name:$VERSION"
  docker build --quiet "$@" --build-arg APP_VERSION="$VERSION" --build-arg GIT_SHA="$SHA" \
    -t "$REG/$name:$VERSION" "$context"
  [[ "${PUSH:-0}" == "1" ]] && docker push --quiet "$REG/$name:$VERSION"
  return 0
}

build monolith monolith --target prod                      # aplikacja monolityczna
for svc in orders payments notifications; do               # mikroserwisy (jeden Dockerfile)
  build "$svc" microservices --build-arg SERVICE="$svc"
done
build web web                                              # frontend PWA + bramka nginx

echo "==> paczka frontendu"
(cd web && APP_VERSION="$VERSION" GIT_SHA="$SHA" npm run --silent build > /dev/null)
mkdir -p dist
tar -czf "dist/web-dist-$VERSION.tar.gz" -C web/dist .
ls -l dist/

echo "==> obrazy"
docker images --format 'table {{.Repository}}:{{.Tag}}\t{{.Size}}' | grep -E "REPOSITORY|$REG/.*:$VERSION"
