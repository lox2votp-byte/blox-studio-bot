# BLOX STUDIO — Android app

A wrapper around the live product at <https://blox-studio-bot.fadehost.app>. It is a
WebView that behaves like an app, not a browser tab: the site stays the product, the
app only adds the shell.

- **Package / applicationId:** `com.bloxstudio.app`
- **Language:** Arabic, RTL, forced regardless of the phone's locale
- **Permissions:** `INTERNET` only
- **minSdk 24, targetSdk 34, compileSdk 34** (Android 7.0 and up)
- **No analytics, no ads, no telemetry, nothing that phones home.**

## What the wrapper does

| Behaviour | Where |
| --- | --- |
| WebView on the site's https URL, JavaScript + DOM storage on, cookies kept across launches (`CookieManager` flush on pause and page finish) | `MainActivity.configureWeb()` |
| Splash in brand navy through `core-splashscreen`, no white flash (`windowSplashScreenBackground`, navy `windowBackground`) | `res/values/themes.xml` |
| Launcher icon: navy `#0B102C` with the gold `#FFB020` BLOX STUDIO mark (adaptive icon + legacy PNGs) | `res/mipmap-*`, `res/drawable-*/ic_launcher_foreground.png` |
| Back goes back inside the site, closes the app only when history is empty | `OnBackPressedCallback` in `onCreate` |
| `t.me` / `telegram.me` → Telegram, `wa.me` / `whatsapp.com` → WhatsApp, `mailto:` → mail app, any other external link → browser | `MainActivity.route()` |
| Film download: the site's «تحميل» link (`GET /film/<id>.mp4`) is caught by a `DownloadListener`, fetched with the session cookie, and saved to **Downloads/BLOX STUDIO** through MediaStore (API 29+, no storage permission) or the app's own Downloads folder (API 24–28), then opened with the phone's video player | `MainActivity.startDownload()` / `saveViaMediaStore()` / `saveViaFiles()` |
| Pull to refresh | `SwipeRefreshLayout` |
| Offline / error screen with «إعادة المحاولة» and «الصفحة الرئيسية» | `res/layout/activity_main.xml` + `showError()` |

The download is implemented in the app, not left to the page's player.

## Building

The APK is built by the workflow [`.github/workflows/android.yml`](../.github/workflows/android.yml)
on `ubuntu-latest`, which already has the Android SDK. The artifact is named
`blox-studio-debug-apk` and contains `app-debug.apk`.

Locally, with a JDK 17 and the Android SDK (`ANDROID_HOME` set, `local.properties` not needed):

```bash
cd android
./gradlew assembleDebug
# -> android/app/build/outputs/apk/debug/app-debug.apk
```

Installing it on a phone: copy the APK to the phone, allow "install unknown apps" for
the file manager / browser you open it from, tap it. Or over USB:
`adb install -r android/app/build/outputs/apk/debug/app-debug.apk`.

## Before a Play Store release (not done yet)

- A real signing key (`keystore.jks` + `signingConfigs.release`), Play App Signing, and
  a `release` build type that is not the debug key.
- `targetSdk` at the level Play currently requires (Play bumps it every year; check the
  current requirement before submitting).
- A privacy policy URL (Play requires one even for an app that collects nothing).
- Store listing: title, short and full description in Arabic, feature graphic, at least
  two phone screenshots, and the content rating questionnaire.
- An `App Bundle` (`.aab`) instead of an APK, and `versionCode` bumps per upload.
- Data safety form (declare "no data collected" if that stays true).
