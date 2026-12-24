# D28 实施报告：Unity 外层路由变体接入

- 日期：2026-10-29
- 分支：`D28-给unity引擎产出功能增加判别逻辑`
- pipeline：`unity_android_pipeline.py` **v1.2.0**（SHA `3fe5e983…`）
- 状态：**代码与测试完成，已提交 `08e0270`；2026-10-30 复审修复见 §5；2026-11-02 生成器换版并完成真实
  export / build-verify / AVD 复验（见 [`reports/D28-Unity变体接入-换版验证.md`](D28-Unity变体接入-换版验证.md)）；
  完整六步真实生产仍待跑**

## 1. 变更清单

| 文件 | 变更 |
|---|---|
| `pipeline/unity_android_pipeline.py` | v1.1.0→1.2.0；`export` 新增必填 `--variant-tool` 与可选 `--variant-seed`；新增 `prepare_variant`、`verify_variant_compiled`、`_asmdef_covering`；导出前注入 `Assets/ShellRuntime/`，导出后在 IL2CPP 中证实类已编译；元数据写 `build/unity-variant.json` |
| `pipeline/test_unity_android_pipeline.py` | 新增 D28 变体测试（生成/元数据、asmdef 拒绝、缺 link.xml、IL2CPP 命中/未命中）；导出编排测试覆盖变体注入与编译证明；版本断言更新 |
| `pipeline/vendor/csharp-variant/` | 固化构建方生成器 `csharp-variant-darwin-arm64`（2026-11-02 换版，SHA `aa55222c…`）+ `VENDOR.md` |
| `config/environment.json` | 新增 `unity_variant{path,sha256,platform}`；`unity_pipeline` 升 v1.2.0 / 新 SHA |
| `pi_factory/engines.py` | Unity 新增环境占位符 `变体生成器路径 → unity_variant.path` |
| `pi_factory/preflight.py` | Unity 预检新增 `unity.variant.path` / `.executable` / `.platform` / `.sha256`（4 项，只读） |
| `templates/交付ZIP生产Prompt-v3-unity.md` | `export` 命令加 `--variant-tool {{变体生成器路径}}`；补充「变体只存在于源码工程、bundle 不携带」说明 |
| `templates/PLACEHOLDERS.md`、`tests/test_prompt.py`、`tests/test_engines.py`、`tests/test_preflight.py`、`tests/test_dispatcher.py` | Unity 占位符 17/92 → **18/93**（复审修复后 18/94）；预检/环境样例补齐 `unity_variant` |
| `decisions/00-生产约束清单.md` | §12 增加 D28 条目；§27 更新当前 Unity 模板/预检/SHA |
| `pipeline/README.md`、`docs/D28-Unity变体接入.md` | 版本与接入说明 |
| `current.md`、`AGENTS.md`、`README.md`、`docs/整体设计.md`、`docs/控制台设计.md` | 当前态同步 |

## 2. 验证

### 2.1 单元/回归

- `python3 -m pytest -q`：**908 passed / 38 skipped / 390 subtests passed**（116.51 s）。
- `python3 pipeline/test_unity_android_pipeline.py`：**105 tests OK**。

### 2.2 真实生成器联调（无 Unity）

用固化后的生成器对临时工程执行 `prepare_variant`，再对已编译的导出工程执行
`verify_variant_compiled`：

```text
className = now33
namespace = ugh71.nts93
token     = ugh71
seed      = net.app.rgomokubgza.jcgpxasktx
compiled matches = 4
matched file = unityLibrary/src/main/Il2CppOutputProject/Source/il2cppOutput/Assembly-CSharp.cpp
```

说明：真实生成器可执行、产物可被 pipeline 解析，IL2CPP 编译证实逻辑在真实导出上命中。

### 2.3 手工预演（代码修改前完成，作为行为基线）

- 源码工程：`prep/scratch/unity-phase4/reexport-project/`（Phase 4 源码再导出副本）
- 变体注入：`Assets/ShellRuntime/now33.cs` + `link.xml`
- 重导出：`build/unity-export-full`（`ExportAndroid` 成功，`now33` 在 `Assembly-CSharp.cpp` 中出现 45 次）
- 对比原始 bundle：新增 4 个 IL2CPP 生成文件、106 个文件变化、解压字节 +4,644,861
- 预演产物：`output/26-10-26/gomokujp4mo3s3kjph/gomokujp4mo3s3kjph-unity-compiled.zip`
  （注意：该包是「携带副本」的预演，**不是 D28 的最终形态**；D28 不再把 `.cs`/`link.xml` 放进 bundle）

## 3. 发现与设计修正

1. **生成器 `-h` 会挂起**（实测 15 s 无输出）；预检不得用 `-h` 探活，只做文件/执行位/平台/SHA 检查。
2. **IL2CPP 的 `.cpp` 按程序集分组**，不按命名空间；编译证实应检索类名符号
   （`struct <类名>_` / `AddComponent_Tis<类名>_`），不能用命名空间文件名。
3. **asmdef 作用域**：工程内其他目录的 asmdef（如 `Panexia.Logic.asmdef`）不影响变体；
   只检查变体目录及其 Assets 祖先目录是否有 asmdef。
4. 生成器不产出 `variant.json`；元数据由 pipeline 从 stdout + 产物解析后写入
   `build/unity-variant.json`。

## 4. 未完成 / 下一步

- 2026-11-02 生成器换版后，已用真实工程 `teenpattib25shmsryxg6`（PLUMAGE）完成
  `export`（`variant.compiled=4`、`loadingScreen.compiled=4`）与 `build-verify`，并在 AVD 冷启动验证
  加载条正常；详见 [`reports/D28-Unity变体接入-换版验证.md`](D28-Unity变体接入-换版验证.md)。
- 复审修复已落在本分支（见 §5），代码已提交；完整六步中的 `package` / `verify-bundle --rebuild`
  仍待跑。
- 建议下一轮：在同一工程跑完整六步
  `preflight → new-project → test → export → build-verify → package → verify-bundle --rebuild`，
  确认 bundle 内**没有** `.cs`/`link.xml`、IL2CPP 中有变体类符号，并归档证据。

## 5. 2026-10-30 复审修复

独立复审对 D28 提出 10 条，经取证后确认 5 条、撤销 5 条（撤销理由见下）。本轮只改失败路径与顺序，
pipeline 版本仍为 v1.2.0，SHA 由 `c54aabc0…` 变为 `3fe5e983…`。

| 条目 | 根因 | 修复 |
|---|---|---|
| B1 先删导出再校验变体 | `clean_export_dir()` 排在 `--variant-tool`/`prepare_variant()` 之前，前置条件失败时上一轮导出已被清空 | `export_project` 调整顺序：先 `prepare_variant()`，再 `clean_export_dir()` |
| B2 生成器异常直穿堆栈 | 只捕获 `FileNotFoundError`/`TimeoutExpired`；`OSError`（架构不符/无执行权限）未捕获，且执行前未清旧日志 | 执行前 `log_path.unlink(missing_ok=True)`；捕获 `OSError` 转 `PipelineError` 并写本次日志；超时分支写已捕获输出 |
| B9 预检硬编码平台 | `variant_platform == "darwin-arm64" == host_platform` 把 config 值抄进代码 | 改为 `variant_platform == host_platform`，平台真值只来自 `config/environment.json` |
| B3 export 不校验生成器 SHA | pipeline 是独立 CLI，不读环境基线；SHA 只在 preflight 校验，而模板六步不含预检 | 不改代码：模板在命令序列前加强制 preflight 行，并要求预检全绿才可开始（模板 18/94） |
| B10 文档状态过期 | 报告与看板写于提交之前 | 回填为“已提交 `08e0270`”，并同步复审判定 |

复审撤销项：①`verify_variant_compiled` 全扫 `il2cppOutput`——实测真实导出 209 个源码文件 / 182 MB、
全扫 0.203 s，不构成性能问题；②`struct <类名>_` 前缀假阳性——生成类名为定长随机标识且导出目录每次清空，
当前不可达；③bundle 边界无断言——检索确认没有代码把 `Assets/ShellRuntime` 复制进导出工程，合同目前不可违反；
④`.asmref` 未覆盖——`prep/`、`example/` 下 asmref 数量为 0，当前无使用；⑤`rmtree(Assets/ShellRuntime)`——
实测目录内容只有 `*.cs`/`*.cs.meta`/`link.xml`/`link.xml.meta`，与“pipeline 独占目录”的文档约定一致。
