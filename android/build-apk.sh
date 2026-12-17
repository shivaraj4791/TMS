#!/bin/sh
# Build the signed customer app.  Usage:
#   TMS_KEYSTORE=/path/markandeya-release.jks TMS_KEYSTORE_PASSWORD=... \
#     ./build-apk.sh https://shop-pc.tail1234.ts.net 7093044897 [versionCode]
# Needs JDK 17+, Android SDK (platforms;android-35, build-tools;35.0.0) and Gradle 8.11+.
# The signing key is NEVER kept in this repository. Keep it with the shop's backups: a lost key
# means customers must uninstall and reinstall to get an update.
set -e
cd "$(dirname "$0")"
[ -n "$1" ] || { echo "Give the shop's public address"; exit 1; }
[ -n "$TMS_KEYSTORE" ] || { echo "Set TMS_KEYSTORE and TMS_KEYSTORE_PASSWORD"; exit 1; }
gradle -q assembleRelease -PshopUrl="$1" -PshopPhone="${2:-}" -PversionCode="${3:-1}" -PversionName="1.${3:-1}"
echo "APK: $(pwd)/app/build/outputs/apk/release/app-release.apk"
