# 创游技能目录

[白名单与加载逻辑](../pi_factory/studio_skills.py)统一管理内置条目与管理员显式启用的自定义文本。新增目录不会自动授予执行能力。正式工程只把已启用技能的名称与用途放入提示，pi 通过 `project_skill` 在本次会话的固定目录中按名称读正文。开发容器看不到这个目录。策划、原型、声音设计、监督没有文件工具，只按角色附加一份启用的本地指南。

通用提示不枚举游戏品类。玩法确认后，开发 Agent 可用 `project_skill` 查阅 `genre-index`，再按实际机制选择对应指南。没有可用的专项指南时仍按玩家目标、输入、反馈、中断和恢复来验收，不限制新玩法。

## 上传自定义 Skill

在管理后台进入「开发设置 → Skill」，选择单个 UTF-8 Markdown 文件或一个 ZIP，可填写单行名称与用途，便于开发 Agent 判断是否需要读取。上传后可以先预览实际文本，确认来源、授权和内容可信，再勾选并保存。不要上传凭据、个人隐私或不宜发给模型的内容。

- ZIP 中放一个 `SKILL.md`，可用外层文件夹包裹。支持同级 `references/` 及其子目录中的 `.md`、`.txt`，按路径排序附在正文后。其他文件跳过，不能通过上传安装依赖、脚本或扩展。依赖脚本的 Skill 只能使用文字部分。
- 单文件上限 10 MiB，ZIP 最多 128 个条目，导入文本合计不超过 10 MiB。支持普通存储或 Deflate。加密、链接、越界路径、多份入口、重复内容均会拒绝。
- [上传服务](../pi_factory/skill_uploads.py)只在内存中读取压缩包。管理库 `uploaded_skills` 表只保存标识、标题和合并后的正文，原压缩包不落盘。启用名单存入 `preferences`。每次开发会话只把可用资料写入 pi 独立临时目录的 `catalog.json`，模型先看到名称与用途，按需调用 `project_skill`。正常退出或异常返回时临时目录自动清理。自定义 Skill 不会注入其他角色。
- 参考 [Agent Skills 格式](https://agentskills.io/specification) 和[校验实现](https://github.com/agentskills/agentskills/blob/main/skills-ref/src/skills_ref/validator.py)的入口约定。这里实现受限的文档导入，支持普通 Markdown，不要求完整的 YAML 元数据，也不提供通用脚本运行环境。

## 来源与取舍

- [OpenAI Game Studio](https://github.com/openai/plugins/tree/e9ae26d8afef9899c8e7cf6b3d50b1755d337cf3/plugins/game-studio) 的 [插件清单](openai/metadata.json) 声明版本 0.1.2 和 MIT，见[许可说明](openai/NOTICE.md)。保留 game-studio、web-game-foundations、phaser-2d-game、game-ui-frontend、sprite-pipeline、game-playtest 六份指南。引擎选择、界面提示、Phaser 架构和试玩清单随对应条目加载。没有引入插件代码、脚本或 3D 参考材料。
- [Anthropic Skills](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills) 的 [frontend-design](anthropic/frontend-design/SKILL.md) 和 [webapp-testing](anthropic/webapp-testing/SKILL.md) 用于界面设计和浏览器诊断。许可见各目录内 LICENSE.txt。保留文档，未导入示例服务器或工具脚本。
- [Meng To Skills](https://github.com/mengto/skills/tree/e822e1e038c94172ed35ecf986c81249795bb7a8/agent-skills/game-development) 的 [build-game-audio-feedback](mengto/build-game-audio-feedback/SKILL.md) 和 [author-game-foley](mengto/author-game-foley/SKILL.md) 用于首触激活、音量优先级和拟音同步。保留 [MIT 许可](mengto/LICENSE)。外部拟音工具示例不授予执行权限。
- [Phaser 4 官方条目](https://github.com/phaserjs/phaser/tree/f23171b8caf432b53c2600fe4bfdb40a608ea08e/skills/audio-and-sound) 的 [audio-and-sound](phaser/audio-and-sound/SKILL.md) 仅作跨场景音乐、音频解锁和销毁参考。保留 [MIT 许可](phaser/LICENSE.md)。不加载 Phaser 运行时。
- 选型时对比了 [skills.sh 的游戏音频条目](https://skills.sh/?q=game-audio)和 GitHub 源码。优先接受独立可读、适用于网页游戏的文档。[ElevenLabs 的音效指南](https://github.com/elevenlabs/skills/tree/0b96c4747da23706eb3dcd1a305f3424417d3c10/sound-effects) 和 [Three.js Audio Generator](https://github.com/majidmanzarpour/threejs-game-skills/tree/def2d5b2525bde4cfc1a4f4be33049f7a09c60c9/skills/threejs-audio-generator) 依赖当前未启用的外部服务，未收录。
- 创游本地维护八份指南，覆盖方案、[声音设计](audio/game-sound-design/SKILL.md)、触摸交互、独立审查、交付检查、纸牌、麻将和三消。玩法由需求决定，分类提示不强制套用规则。
- 参考 [pi 技能机制](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md) 的按需加载。为避免给开发进程开放宿主文件读取和命令权限，使用[受限工具](../pi_factory/project_tools.mjs)完成读取，禁止根据指南执行外部脚本、安装和发布。

指南是参考资料。当前编译环境只包含已有 Web 工具链，未预装 Phaser，也不会因为启用指南获得外部生图、联网或真机测试能力。上游文档中未收录的相对路径不可用。更新前检查来源版本、许可证、正文外链和本地工具兼容性，勿直接同步脚本。
