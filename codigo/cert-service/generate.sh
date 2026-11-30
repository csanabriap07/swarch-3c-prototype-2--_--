#!/bin/sh
# Generates a local certification authority and a server certificate for Kanasta.
# The files are written to /certs (bind-mounted to codigo/cert-service/out).
# The same certificate is valid for localhost, the store host name and both
# containers, so the browser and the services can verify the same identity.
set -eu

DIR=${CERT_DIR:-/certs}
DAYS=${CERT_DAYS:-825}

mkdir -p "$DIR"

if [ -s "$DIR/ca.crt" ] && [ -s "$DIR/server.crt" ] && [ -s "$DIR/server.key" ]; then
  echo "[certs] certificados ya existen en $DIR; no se regeneran"
  exit 0
fi

echo "[certs] generando CA local"
openssl req -x509 -newkey rsa:4096 -sha256 -days "$DAYS" -nodes \
  -keyout "$DIR/ca.key" -out "$DIR/ca.crt" \
  -subj "/C=CO/O=Kanasta/OU=Arquitectura/CN=Kanasta Local CA" \
  -addext "basicConstraints=critical,CA:TRUE" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null

cat > "$DIR/server.ext" <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:kanasta.local,DNS:localhost,DNS:web,DNS:api-gateway,IP:127.0.0.1
EOF

echo "[certs] generando certificado del servidor"
openssl req -newkey rsa:2048 -sha256 -nodes \
  -keyout "$DIR/server.key" -out "$DIR/server.csr" \
  -subj "/C=CO/O=Kanasta/OU=Arquitectura/CN=kanasta.local" 2>/dev/null

openssl x509 -req -in "$DIR/server.csr" \
  -CA "$DIR/ca.crt" -CAkey "$DIR/ca.key" -CAcreateserial \
  -out "$DIR/server.crt" -days "$DAYS" -sha256 \
  -extfile "$DIR/server.ext" 2>/dev/null

rm -f "$DIR/server.csr" "$DIR/server.ext" "$DIR/ca.srl"
chmod 644 "$DIR/ca.crt" "$DIR/server.crt"
chmod 600 "$DIR/ca.key" "$DIR/server.key"

echo "[certs] listo:"
openssl x509 -in "$DIR/server.crt" -noout -subject -issuer -dates
