#!/bin/sh
# Lo corremos NOSOTROS (no el cliente). Construye las imágenes y arma un solo .tar.gz para llevar al servidor
# del cliente e instalar SIN internet y SIN código fuente.
# Uso:  ./instalacion/empaquetar.sh "Nombre de la Empresa" [version]
# Resultado:  dist/checador-<version>.tar.gz
set -eu
cd "$(dirname "$0")/.."                      # raíz del proyecto (tenants/checador-demo)
EMPRESA="${1:-Cliente}"
VERSION="${2:-$(date +%Y.%m.%d)}"
SALIDA="dist"; PKG="checador-$VERSION"
export VERSION EMPRESA_NOMBRE="$EMPRESA"

echo "== Construyendo imágenes ($VERSION) para: $EMPRESA"
docker compose build

echo "== Guardando imágenes (incluye Postgres, para no bajar nada en el cliente)"
rm -rf "$SALIDA/$PKG"; mkdir -p "$SALIDA/$PKG"
docker save postgres:15-alpine \
  "checador-backend:$VERSION" "checador-frontend:$VERSION" "checador-respaldo:$VERSION" \
  | gzip > "$SALIDA/$PKG/imagenes.tar.gz"

echo "== Copiando lo necesario para instalar (sin código fuente)"
cp docker-compose.yml "$SALIDA/$PKG/"
cp instalacion/instalar.sh instalacion/actualizar.sh instalacion/configurar_ntp.sh instalacion/configurar_ntp.ps1 "$SALIDA/$PKG/"
cp instalacion/LEEME.txt docs/GUIA_INSTALACION.md docs/GUIA_USUARIO.md "$SALIDA/$PKG/"
printf 'VERSION="%s"\nEMPRESA="%s"\n' "$VERSION" "$EMPRESA" > "$SALIDA/$PKG/version.txt"

( cd "$SALIDA" && tar czf "$PKG.tar.gz" "$PKG" && rm -rf "$PKG" )
echo "== Listo: $SALIDA/$PKG.tar.gz"
echo "   En el servidor del cliente: tar xzf $PKG.tar.gz && cd $PKG && sudo ./instalar.sh"
