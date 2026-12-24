# AGENTS.md

独立产品「创游」。本地网页入口为 `./bin/linkcat web`，服务见 `pi_factory/studio.py`，界面与离线样例在 `pi_factory/studio_web/`。只监听本机，试玩与创作隔离。网页测试用临时作品目录，不能操作用户数据。

当前通用入口为 `bin/linkcat` 和 `pi_factory.game`，AI 方案和授权在 `pi_factory/creation.py`，浏览器检查在 `pi_factory/game_preview.py`。普通回归用 `uv run --locked python -m pytest tests`。真实浏览器测试显式设置 `LINKCAT_TEST_BROWSER=1`，使用离线模型替身。未经用户明确授权不得执行付费的 `--generate`、网页真实模型讨论、制作或重试。

本仓库面向**本地网页中的对话式小游戏创作**。新方向先读[产品约定](decisions/01-通用小游戏任务.md)、[整体设计](docs/整体设计.md)和[开发计划](docs/通用小游戏开发计划.md)。进度以 [current.md](current.md) 和实际代码为准。规划中的能力不能当作现有命令执行。

管理后台是独立的本机应用，见 `pi_factory/admin.py` 和 `pi_factory/admin_web/`。不要在创作台暴露后台入口、管理接口或静态资源。部署配置来自根目录 `.env`，禁止输出、复制或提交实际凭据。管理库保存管理员和运行参数。测试必须隔离管理库、作品库和凭据，不能修改用户正在使用的设置。

[开发指南](skills/README.md)只允许白名单内的文本按需加载。只向工程开发开放受控项目工具，模型及管理凭据不得进入游戏工作区。运行时变更后使用 `uv run --locked python tools/sync_agent_runtime.py manifest` 生成清单，核对差异。执行 `CHUANGYOU_TEST_ENGINE=1 LINKCAT_TEST_BROWSER=1 uv run --locked python -m pytest tests` 可验证已安装的本地镜像、Chrome 和离线模型链路。

原生应用生产线已退役。历史报告与归档不作为创游工作流的约束。
