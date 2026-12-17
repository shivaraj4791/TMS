# Customer Android app

A small app (about 30 KB) that opens the shop's customer page: mobile + bill number once, then it
remembers the order and opens it directly. Call and WhatsApp buttons open the phone's own apps.
If the shop computer cannot be reached, it shows a bilingual "try again / call shop" screen.

Build (needs JDK 17+, Android SDK platform 35 + build-tools 35, Gradle 8.11+):

    TMS_KEYSTORE=/safe/place/markandeya-release.jks TMS_KEYSTORE_PASSWORD=... \
      ./build-apk.sh https://<shop-pc>.<tailnet>.ts.net 7093044897 1

Then in the shop app: Settings & Backup → Customer app (Android) → upload `app-release.apk`.
Increase the last number (versionCode) for every new build.

The signing key is never committed. Keep it with the shop's backups; every update must be signed
with the same key or customers have to uninstall and reinstall.
