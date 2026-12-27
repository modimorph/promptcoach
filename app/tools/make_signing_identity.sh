#!/bin/bash
set -e
NAME="PromptCoach Local Signing"
KC_ARGS=(); [ -n "$KEYCHAIN" ] && KC_ARGS=("$KEYCHAIN")
list() { security find-identity -p codesigning "${KC_ARGS[@]}" 2>/dev/null; }
pick() { list | grep -F "$1" | grep -v CSSMERR | head -1 | sed -E 's/^[[:space:]]*[0-9]+\) ([0-9A-F]{40}) "(.*)".*/\2/'; }
[ -n "$SIGN_IDENTITY" ] && { echo "$SIGN_IDENTITY"; exit 0; }
if [ -z "$KEYCHAIN" ]; then
  for kind in "Developer ID Application" "Apple Development"; do
    id=$(security find-identity -v -p codesigning | grep -F "$kind" | head -1 | sed -E 's/^[[:space:]]*[0-9]+\) ([0-9A-F]{40}) "(.*)".*/\2/')
    [ -n "$id" ] && { echo "$id"; exit 0; }
  done
fi
id=$(list | grep -F "$NAME" | head -1 | sed -E 's/^[[:space:]]*[0-9]+\) ([0-9A-F]{40}) "(.*)".*/\2/')
[ -n "$id" ] && { echo "$id"; exit 0; }
W=$(mktemp -d /tmp/pc-sign.XXXXXX); trap 'rm -rf "$W"' EXIT
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$W/k.pem" -out "$W/c.pem" -days 3650 -subj "/CN=$NAME" \
  -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=critical,codeSigning" >/dev/null 2>&1
openssl pkcs12 -export -inkey "$W/k.pem" -in "$W/c.pem" -out "$W/c.p12" -passout pass:pc \
  -keypbe PBE-SHA1-3DES -certpbe PBE-SHA1-3DES -macalg sha1 >/dev/null 2>&1 \
  || openssl pkcs12 -export -legacy -inkey "$W/k.pem" -in "$W/c.pem" -out "$W/c.p12" -passout pass:pc >/dev/null 2>&1
security import "$W/c.p12" ${KEYCHAIN:+-k "$KEYCHAIN"} -P pc -T /usr/bin/codesign >/dev/null
[ -z "$KEYCHAIN" ] && security add-trusted-cert -r trustRoot -p codeSign "$W/c.pem" >/dev/null 2>&1 || true
echo "$NAME"
