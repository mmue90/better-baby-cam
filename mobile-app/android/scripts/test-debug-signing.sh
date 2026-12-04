#!/usr/bin/env bash
# Ausschließlich kurzlebiger Testschlüssel. Keine CI-/Release-Secrets erforderlich.
set -euo pipefail
umask 077
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/babycam-debug-test.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
export ANDROID_DEBUG_KEYSTORE_PASSWORD="$(openssl rand -hex 24)"
export ANDROID_DEBUG_KEY_PASSWORD="$ANDROID_DEBUG_KEYSTORE_PASSWORD"
export ANDROID_DEBUG_KEY_ALIAS="fixture"
keytool -genkeypair -keystore "$work/fixture.p12" -storetype PKCS12 -alias fixture \
  -keyalg RSA -keysize 2048 -validity 2 -dname "CN=Temporary CI fixture" \
  -storepass:env ANDROID_DEBUG_KEYSTORE_PASSWORD >/dev/null 2>&1
export ANDROID_DEBUG_KEYSTORE_BASE64="$(base64 -w 0 "$work/fixture.p12")"
export ANDROID_DEBUG_CERT_SHA256="$(keytool -exportcert -keystore "$work/fixture.p12" -storetype PKCS12 -alias fixture \
  -storepass:env ANDROID_DEBUG_KEYSTORE_PASSWORD | sha256sum | cut -d ' ' -f 1)"
[[ "$ANDROID_DEBUG_CERT_SHA256" =~ ^[0-9a-f]{64}$ ]]
script="$(dirname "$0")/sign-lab-debug.sh"
bash "$script" "$1" "$2" "$work/first"
bash "$script" "$1" "$2" "$work/second"
cmp "$work/first/signer-sha256.txt" "$work/second/signer-sha256.txt"
(cd "$work/first"; sha256sum -c ./*.apk.sha256)
export ANDROID_DEBUG_CERT_SHA256="$(printf '%064d' 0)"
if bash "$script" "$1" "$2" "$work/rejected"; then
  echo "Falscher Zertifikatsfingerprint wurde akzeptiert." >&2; exit 1
fi
[[ ! -e "$work/rejected" ]]
