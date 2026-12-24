# Production environment (task gomokujp4mo3s3kjph · PANEXIA)

All values below were read from the machine that produced this delivery. Nothing was
upgraded or substituted: the public pipeline validates Unity, JDK, SDK and NDK before it
runs, and it refuses to continue on a version mismatch.

| Item | Value |
| --- | --- |
| Host | macOS 26.6.1 (arm64) |
| Engine | Unity 2022.3.62f2 (2D template, batch mode) |
| Public pipeline | `/Users/openclaw/workspace/pi/pipeline/unity_android_pipeline.py` v1.1.0, sha256 `d1dace0daaf4831a7c8a38cd5ced308540c5c27fd9e2411b9185ec37f1fc78c9` |
| Unity JDK | Temurin OpenJDK 11.0.14.1+1 (Unity-bundled, `PlaybackEngines/AndroidPlayer/OpenJDK`) |
| Android SDK | `/Users/openclaw/Library/Android/sdk` |
| Android build-tools | 36.0.0 (selected by the pipeline; 35.0.0 / 36.1.0 / 37.0.0 also installed) |
| Android platforms | android-35, android-36, android-36.1 |
| Unity NDK | 23.1.7779620 (Unity-bundled) |
| Gradle | 7.5.1 launcher from `PlaybackEngines/AndroidPlayer/Tools/gradle` (no wrapper download) |
| AVD | `Pixel_10` · arm64-v8a · google_apis_playstore_ps16k · Android 17 (API 37) · 1080x2424 @ 420dpi |
| Scripting backend | IL2CPP, ARM64 only, no AAB/split |
| Delivery SDK window | compileSdk 36, targetSdk 36, minSdk 24 |

## Devices actually used for runtime evidence

| Purpose | Device | Notes |
| --- | --- | --- |
| Runtime screenshots, gameplay checks, poster sources | emulator `Pixel_10` (`emulator-5554`) | booted headless (`-gpu swiftshader_indirect -no-audio`), landscape 2424x1080 screenshots taken with `adb exec-out screencap` |

The acceptance APK installed on this device is the APK produced by
`unity_android_pipeline.py build-verify` from the final Export Project
(`evidence/acceptance.apk`), not an editor preview and not a debug build of a subset.

## Reproduce

```bash
python3 /Users/openclaw/workspace/pi/pipeline/unity_android_pipeline.py --version
# new-project -> test -> export -> build-verify -> package -> verify-bundle --rebuild
```

Full command lines, logs and version fields are recorded in
`evidence/production-evidence-manifest.json`, `evidence/reports/03-unity-android-build-runtime.md`
and `evidence/build-logs/`.
