#!/usr/bin/env bash
# APK signieren, ohne Gradle oder Anwendungscode mit dem Signierschlüssel auszuführen.
set -euo pipefail
umask 077
if [[ $# != 3 ]]; then echo "Aufruf: sign-lab-debug.sh UNSIGNED_APK VERSION_CODE AUSGABEVERZEICHNIS" >&2; exit 2; fi
input="$1"
version_code="$2"
output="$3"
[[ -f "$input" && "$version_code" =~ ^[1-9][0-9]{0,9}$ ]]
: "${ANDROID_HOME:?Android SDK fehlt}"
: "${ANDROID_DEBUG_KEYSTORE_BASE64:?Debug-Keystore fehlt}"
: "${ANDROID_DEBUG_KEYSTORE_PASSWORD:?Debug-Keystore-Passwort fehlt}"
: "${ANDROID_DEBUG_KEY_ALIAS:?Debug-Alias fehlt}"
: "${ANDROID_DEBUG_KEY_PASSWORD:?Debug-Schlüsselpasswort fehlt}"
: "${ANDROID_DEBUG_CERT_SHA256:?Erwarteter Zertifikatsfingerprint fehlt}"
expected="$(printf '%s' "$ANDROID_DEBUG_CERT_SHA256" | tr -d ':[:space:]' | tr '[:upper:]' '[:lower:]')"
[[ "$expected" =~ ^[0-9a-f]{64}$ ]]
tools="$ANDROID_HOME/build-tools/35.0.0"
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/babycam-debug-sign.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
# Keine Passwörter auf der Kommandozeile, keine Ausgabe von Schlüsselmaterial.
printf '%s' "$ANDROID_DEBUG_KEYSTORE_BASE64" | base64 --decode > "$work/debug.p12"
unset ANDROID_DEBUG_KEYSTORE_BASE64
"$tools/zipalign" -P 16 -f 4 "$input" "$work/aligned.apk"
"$tools/apksigner" sign --ks "$work/debug.p12" --ks-type PKCS12 \
  --ks-key-alias "$ANDROID_DEBUG_KEY_ALIAS" \
  --ks-pass env:ANDROID_DEBUG_KEYSTORE_PASSWORD --key-pass env:ANDROID_DEBUG_KEY_PASSWORD \
  --out "$work/signed.apk" "$work/aligned.apk"
"$tools/apksigner" verify --verbose --print-certs "$work/signed.apk" > "$work/verification.txt"
mapfile -t digests < <(sed -nE 's/^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-fA-F]+)$/\1/p' "$work/verification.txt")
if [[ ${#digests[@]} != 1 || "${digests[0],,}" != "$expected" ]]; then
  echo "Unerwartetes Signaturzertifikat – keine APK veröffentlicht." >&2; exit 1
fi
"$tools/zipalign" -c -P 16 4 "$work/signed.apk"
package="$("$tools/aapt" dump badging "$work/signed.apk" | sed -n '1p')"
if [[ "$package" != "package: name='io.github.mmue90.betterbabycam.prototype.debug' versionCode='$version_code' "* ]]; then
  echo "Unerwartete Application-ID oder Versionsnummer." >&2; exit 1
fi
# Erst nach allen Prüfungen freigeben. Keine Schlüsseldatei im Artefakt.
mkdir -p "$output"
asset="better-baby-cam-lab-debug-$version_code.apk"
cp "$work/signed.apk" "$output/$asset"
(
  cd "$output"
  sha256sum "$asset" > "$asset.sha256"
  printf '%s\n' "$expected" > signer-sha256.txt
)
echo "Debug-APK geprüft: VersionCode $version_code, SHA-256-Zertifikat $expected"
