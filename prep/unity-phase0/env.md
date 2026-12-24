# D26 Phase 0 环境实测

> 注：本文件是 2026-10-23 的 Phase 0 快照；2026-10-24 起 `record_env.sh` 会额外输出 AVD 探测行，
> 重跑即更新。

- 记录时间：2026-10-23T12:37:36Z
- 主机：macOS 26.6.1 / arm64

| 项 | 值 | 存在 |
|---|---|---|
| Unity CLI | `/Applications/Unity/Hub/Editor/2022.3.62f2/Unity.app/Contents/MacOS/Unity` | ✅ |
| Unity -version | `2022.3.62f2` | true |
| AndroidPlayer | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer` | ✅ |
| JDK | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/OpenJDK` | ✅ |
| Android SDK | `$HOME/Library/Android/sdk` (外部) | ✅ |
| platforms | `android-35 android-36 android-36.1` | - |
| build-tools | `35.0.0 36.0.0 36.1.0 37.0.0` | - |
| NDK（Unity 自带） | `23.1.7779620` `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/NDK` | ✅ |
| SDK 内 NDK（备查） | `21.4.7075529 28.1.13356709` | - |
| Gradle（bin） | `/Applications/Unity/Hub/Editor/2022.3.62f2/PlaybackEngines/AndroidPlayer/Tools/gradle/bin/gradle` | ❌ |
| Gradle（bundled lib） | `7.5.1` | ✅ |
| aapt2 | `$HOME/Library/Android/sdk/build-tools/36.1.0/aapt2` | ✅ |
| 许可文件 | `$HOME/Library/Unity/licenses/UnityEntitlementLicense.xml` | ✅ |
| 磁盘可用 | 177 GB | - |

> 许可文件仅检查存在性，内容不读取、不打印。
