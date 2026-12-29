"""本机 Skill 上传、按需加载及用量看板，使用临时管理库。"""

import base64
import io
import json
import os
import stat
import subprocess
import zipfile

import pytest

from pi_factory import game_preview, skill_uploads, studio_config, studio_runs, studio_skills
from tests.test_studio import call, rejected
from tests import test_studio_admin

management = test_studio_admin.management


def pack(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, body in files.items():
            z.writestr(name, body)
    return data.getvalue()


def upload(data, filename="skill.zip"):
    return {"filename": filename, "content": base64.b64encode(data).decode()}


def test_skill_readback_mismatch(management):
    auth = test_studio_admin.login(management)
    with studio_config.database() as db:
        db.executescript("""
            CREATE TRIGGER change_body AFTER INSERT ON uploaded_skills
            BEGIN UPDATE uploaded_skills SET body='changed' WHERE id=NEW.id; END;
        """)
    rejected(409, management, "skills", upload(b"# Check", "test.md"), **auth)


def sample():
    return pack(
        {
            "example/SKILL.md": "---\nname: test-example\n---\n# 交互检查\n演示正文",
            "example/references/rules.md": "规则示例",
            "example/scripts/ignored.py": "NEVER_LOAD",
            "example/image.png": b"\x00",
        }
    )


def symlink():
    link = zipfile.ZipInfo("references/link.md")
    link.external_attr = (stat.S_IFLNK | 0o755) << 16
    return link


@pytest.mark.parametrize(
    "data",
    [
        b"broken",
        pack({"README.md": "text"}),
        pack({"SKILL.md": "a", "b/SKILL.md": "b"}),
        pack({"SKILL.md": "a", "../oops.md": "evil"}),
        pack({"SKILL.md": "a", symlink(): "../../local"}),
        pack({"SKILL.md": b"\xff"}),
        pack({"SKILL.md": "\0"}),
    ],
)
def test_invalid_archive(data):
    with pytest.raises(ValueError):
        skill_uploads.store(skill_uploads.Upload(**upload(data)))


def test_upload_limits(management):
    auth = test_studio_admin.login(management)
    limit = 10 * 1024 * 1024
    assert call(management, "admin", **auth)["skillMaxMiB"] == 10
    content = b"x" * limit
    item = call(management, "skills", upload(content, "test.md"), **auth)
    assert len(skill_uploads.documents([item["id"]])[item["id"]][1]) == limit
    rejected(422, management, "skills", upload(content + b"x", "test.md"), **auth)
    rejected(422, management, "skills", upload(pack({"SKILL.md": "a", "references/big.md": content})), **auth)
    assert call(management, "skills", upload(pack({"SKILL.md": b"y" * limit})), **auth)["id"]


def test_authenticated_upload_and_isolation(management, tmp_path):
    auth = test_studio_admin.login(management)
    payload = upload(sample())
    rejected(401, management, "skills", payload)
    rejected(403, management, "skills", payload, Origin="https://wrong.invalid", **auth)
    rejected(422, management, "skills", upload(b"broken"), **auth)
    item = call(management, "skills", payload, **auth)
    assert item["ignored"] == 2 and item["references"] == 1
    key = item["id"]
    rejected(401, management, "skills/" + key)
    rejected(422, management, "skills", payload, **auth)
    raw = call(management, "skills/" + key, **auth)["body"]
    assert "规则示例" in raw and "NEVER_LOAD" not in raw
    config = call(management, "admin", **auth)
    assert "演示正文" not in json.dumps(config, ensure_ascii=False)
    cfg = studio_config.load()
    assert key not in studio_skills.instructions(cfg, "开发", tmp_path)
    payload = {"version": config["version"], "settings": config["settings"]}
    payload["settings"]["enabled_uploads"] = ["unknown"]
    rejected(422, management, "admin", payload, **auth)
    payload["settings"]["enabled_uploads"] = [key]
    call(management, "admin", payload, **auth)
    cfg = studio_config.load()
    prompt = studio_skills.instructions(cfg, "开发", tmp_path)
    assert key in prompt and "演示正文" not in prompt
    assert json.loads((tmp_path / "catalog.json").read_text())[key] == raw
    # 调用开发 Agent 使用的同一个读取工具，不执行容器命令，也不向模型发请求。
    tool = (studio_config.ROOT / "pi_factory/project_tools.mjs").as_uri()
    result = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            """
          const {default:register} = await import(process.argv[1])
          let skill
          register({registerTool(tool){if(tool.name==='project_skill')skill=tool}})
          const response=await skill.execute('offline',{name:process.argv[2]})
          process.stdout.write(response.content[0].text)
        """,
            tool,
            key,
        ],
        cwd=tmp_path,
        check=True,
        text=True,
        capture_output=True,
        timeout=8,
        env={"PATH": os.environ["PATH"], "CHUANGYOU_RUNNER": "a" * 64},
    )
    assert result.stdout == raw
    assert "演示正文" not in studio_skills.instructions(cfg, "监督", tmp_path)
    assert not (tmp_path / "example").exists()
    assert (
        call(management, "skills", upload("# 简单文档".encode(), "test.md"), **auth)["title"] == "简单文档"
    )


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="显式启用浏览器")
def test_usage_and_upload_web(management, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    cfg = studio_config.load()
    for i in range(62):
        author = ("a" if i == 0 else "b") * 32
        with studio_runs.scope(tmp_path, "job-" + str(i), "创作 " + str(i), author=author, project=author):
            with studio_runs.agent("开发" if i == 0 else "策划", cfg):
                usage = {
                    "input": 10,
                    "output": 2,
                    "cacheRead": 7,
                    "cacheWrite": 1,
                    "cost": {"total": 0.012},
                }
                if i == 1:
                    usage.pop("cost")
                studio_runs.current.get().observe(
                    {
                        "type": "message_end",
                        "message": {"role": "assistant", "stopReason": "stop", "usage": usage},
                    }
                )
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(6000)
        page.goto(management)
        page.locator("[name=username]").fill("admin")
        page.locator("[name=password]").fill("test-owner-only")
        page.locator("#login button").click()
        expect(page.locator("#total")).to_have_text("2")
        expect(page.locator("#tokens")).to_have_text("1,240")
        page.locator("#tokens").click()
        expect(page.locator("#agentView")).to_be_visible()
        expect(page.locator("#agentTokens")).to_have_text("1,240")
        expect(page.locator("#groupBy")).to_have_value("project")
        expect(page.locator("#groups button")).to_have_count(2)
        page.locator("#expandRange").click()
        expect(page.locator("#agentCalls")).to_have_text("62")
        expect(page.locator("#agentCost")).to_have_text("$0.732 *")
        expect(page.locator("#legend")).to_contain_text("缓存读取 434")
        page.locator("#groupBy").select_option("author")
        expect(page.locator("#groups button")).to_have_count(2)
        page.get_by_role("button", name="作者 aaaaaaaaaa").click()
        expect(page.locator("#groupBy")).to_have_value("project")
        expect(page.locator("#agentTokens")).to_have_text("20")
        page.locator("#groups button").click()
        page.locator("#groups button").click()
        expect(page.locator("#taskFilter")).to_have_value("job-0")
        expect(page.locator("#agentCost")).to_have_text("$0.012")
        page.locator("[data-view=home]").click()
        with page.expect_response(management + "/api/admin"):
            page.locator("[data-view=config]").click()
        page.locator("[data-view=monitor]").click()
        expect(page.locator("#taskFilter")).to_have_value("job-0")
        page.locator("#tasksTab").click()
        expect(page.locator("#matches")).to_have_text("共 1 条")
        page.locator("#runs summary").click()
        page.locator("#runs button.link").click()
        page.locator("#clearFilters").click()
        page.locator("#roleFilter").select_option("策划")
        expect(page.locator("#agentCalls")).to_have_text("61")
        for width in (360, 1280):
            page.set_viewport_size({"width": width, "height": 740})
            assert page.locator(".monitorBody").evaluate("e=>e.scrollWidth<=e.clientWidth")
        page.locator("[data-view=config]").click()
        page.locator("[data-pane=guides]").click()
        expect(page.locator("#uploadHelp")).to_contain_text("10 MiB")
        page.locator("#skillFile").set_input_files(
            {"name": "large.md", "mimeType": "text/markdown", "buffer": b"x" * (10 * 1024 * 1024 + 1)}
        )
        page.locator("#uploadSkill").click()
        expect(page.locator("#uploadState")).to_contain_text("不超过 10 MiB")
        page.locator("#skillFile").set_input_files(
            {"name": "example.zip", "mimeType": "application/zip", "buffer": sample()}
        )
        page.locator("#uploadSkill").click()
        expect(page.locator("#uploadState")).to_contain_text("跳过 2 个文件")
        expect(page.locator("#feedback")).to_have_text("Skill 上传成功")
        checkbox = page.locator("#skills input[data-custom]")
        expect(checkbox).not_to_be_checked()
        page.locator("#skills .link").click()
        expect(page.locator("#previewBody")).to_contain_text("规则示例")
        page.locator("#closePreview").click()
        checkbox.check()
        page.locator("#save").click()
        expect(page.locator("#feedback")).to_have_text("保存成功")
        page.locator("#reload").click()
        expect(checkbox).to_be_checked()
        assert studio_config.load().enabled_uploads == [checkbox.input_value()]
        browser.close()
