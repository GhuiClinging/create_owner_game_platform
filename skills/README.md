# 创游技能目录

[白名单与加载逻辑](../pi_factory/studio_skills.py)是唯一的目录入口。后台只允许开关已审核的条目。新增目录不会自动授予执行能力。正式工程只把已启用技能的名称与用途放入提示，pi 通过 `project_skill` 在本次会话的固定目录中按名称读正文。开发容器看不到这个目录。策划、原型、监督没有文件工具，只按角色附加一份启用的本地指南。

通用提示不枚举游戏品类。玩法确认后，开发 Agent 可用 `project_skill` 查阅 `genre-index`，再按实际机制选择对应指南。没有可用的专项指南时仍按玩家目标、输入、反馈、中断和恢复来验收，不限制新玩法。

## 来源与取舍

- [OpenAI Game Studio](https://github.com/openai/plugins/tree/e9ae26d8afef9899c8e7cf6b3d50b1755d337cf3/plugins/game-studio) 的 [插件清单](openai/metadata.json) 声明版本 0.1.2 和 MIT，见[许可说明](openai/NOTICE.md)。保留 game-studio、web-game-foundations、phaser-2d-game、game-ui-frontend、sprite-pipeline、game-playtest 六份指南。引擎选择、界面提示、Phaser 架构和试玩清单随对应条目加载。没有引入插件代码、脚本或 3D 参考材料。
- [Anthropic Skills](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills) 的 [frontend-design](anthropic/frontend-design/SKILL.md) 和 [webapp-testing](anthropic/webapp-testing/SKILL.md) 用于界面设计和浏览器诊断。许可见各目录内 LICENSE.txt。保留文档，未导入示例服务器或工具脚本。
- 创游本地维护七份指南，覆盖方案、触摸交互、独立审查、交付检查、纸牌、麻将和三消。玩法由需求决定，分类提示不强制套用规则。
- 参考 [pi 技能机制](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md) 的按需加载。为避免给开发进程开放宿主文件读取和命令权限，使用[受限工具](../pi_factory/project_tools.mjs)完成读取，禁止根据指南执行外部脚本、安装和发布。

指南是参考资料。当前编译环境只包含已有 Web 工具链，未预装 Phaser，也不会因为启用指南获得外部生图、联网或真机测试能力。上游文档中未收录的相对路径不可用。更新前检查来源版本、许可证、正文外链和本地工具兼容性，勿直接同步脚本。
