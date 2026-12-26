"""创游的独立验收只用临时测试页面和离线模型回复。"""

import json
import os

import pytest
from PIL import Image

from pi_factory import game, game_preview, quality, studio_runs

DRAG = {"drag": "#surface", "at": [0.2, 0.5], "to": [0.8, 0.5], "target": "#result", "text": "drag"}
HOLD = {"hold": "#surface", "ms": 300, "target": "#result", "text": "hold"}


def test_design_is_independent_and_tracks_gaps(monkeypatch):
    state = {
        "spec": {"brief": "连续操作"},
        "source": {"snapshot": "private-source"},
        "plan": {"checks": ["拖动", "长按"], "invariants": ["拖动"], "backlog": ["手感"]},
    }
    data = {
        "cases": [{"name": "连续操作", "steps": [DRAG, HOLD], "covers": ["R1", "R2"]}],
        "manual": [{"covers": ["R3"], "reason": "用手感受回弹"}],
    }

    def reply(prompt, receipt):
        assert studio_runs.role.get() == "独立测试"
        assert "private-source" not in prompt
        return json.dumps(data)

    monkeypatch.setattr(game, "ask_pi", reply)
    before = studio_runs.role.get()
    result = quality.prepare(state, {})
    assert studio_runs.role.get() == before
    assert result["requirements"] == {"R1": "拖动", "R2": "长按", "R3": "手感"}
    assert result["manual"] == data["manual"]
    for refs in (["R1"], ["R1", "R2", "R0"]):
        data["cases"][0]["covers"] = refs
        with pytest.raises(ValueError, match="覆盖"):
            quality.prepare(state, {})
    data["cases"][0].update(covers=["R1", "R2"], steps=[DRAG, {"run": "js"}])
    with pytest.raises(ValueError, match="有效"):
        quality.prepare(state, {})


@pytest.mark.parametrize(
    "step",
    [
        dict(DRAG, click="button"),
        dict(HOLD, ms=True),
        dict(HOLD, ms=0),
        dict(DRAG, to=[2, 0.5]),
        dict(DRAG, to=DRAG["at"]),
        dict(HOLD, to=[0.3, 0.4]),
        {"click": "button", "ms": 500, "visible": "main"},
    ],
)
def test_bad_input_action(step):
    with pytest.raises(game_preview.PlayError):
        game_preview.scenarios(json.dumps([step, HOLD]))


STATE = {"state": True, "items": "#board button", "count": 2}
STABLE = {"click": "#locked", "target": "#score", "text": "0", "stableMs": 300}


@pytest.mark.parametrize(
    "step",
    [
        dict(STATE, state=1),
        dict(STATE, click="#x"),
        dict(STATE, at=[0.2, 0.5]),
        dict(STATE, stableMs=300),
        {"state": True, "changed": "#x"},
        dict(STABLE, stableMs=True),
        dict(STABLE, stableMs=0),
        dict(STABLE, stableMs=5001),
        {"click": "#x", "stableMs": 300, "color": "#x"},
        {"click": "#x", "reachable": "#board"},
    ],
)
def test_reject_invalid_state_check(step):
    with pytest.raises(game_preview.PlayError, match="第 2 步"):
        game_preview.scenarios(json.dumps([DRAG, step, HOLD]))


def test_no_static_replay_or_replacement_of_real_actions():
    samples = [{"action": action} for action in [STATE, STABLE, DRAG, STATE, HOLD, STATE]]
    assert game_preview.sample_steps(samples) == [3, 5]
    for steps in ([STATE, STABLE], [STATE, DRAG, STABLE]):
        with pytest.raises(game_preview.PlayError, match="真实|实际"):
            game_preview.scenarios(json.dumps(steps))
        with pytest.raises(ValueError):
            quality.validate(
                {"cases": [{"name": "复核", "covers": ["R1"], "steps": steps}]}, {"R1": "操作"}
            )


def test_feedback_is_scoped_to_the_bad_case_and_does_not_echo_model_output(monkeypatch):
    state = {"spec": {"brief": "操作"}, "plan": {"checks": ["重开"]}}
    case = {"name": "操作", "covers": ["R1"], "steps": [DRAG, HOLD]}
    answers = iter(
        [
            "",
            "<tool>secret</tool>",
            json.dumps(
                {"cases": [case], "manual": [{"covers": ["R1"], "reason": "观察", "steps": ["secret"]}]}
            ),
            json.dumps({"cases": [dict(case, steps=[DRAG, {"click": "secret"}])]}),
            json.dumps({"cases": [case]}),
        ]
    )
    prompts = []

    def reply(prompt, receipt):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr(game, "ask_pi", reply)
    last = None
    for issue in ["JSON", "JSON", "manual.0.steps", "第 1 条用例第 2 步"]:
        receipt = {}
        with pytest.raises(ValueError, match=issue):
            quality.prepare(state, receipt, previous=last)
        last = receipt["validationError"]
        assert issue in last and "secret" not in last
    assert quality.prepare(state, {}, previous=last)["cases"] == [case]
    assert last in prompts[-1] and len(prompts) == 5


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_initial_state_wrong_input_and_real_reset(tmp_path):
    view = {"width": 390, "height": 844, "input": "touch"}
    html = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <div id="board"><button id="locked" onclick="BAD">locked</button>
    <button id="add" onclick="document.querySelector('#score').textContent='1'">add</button></div>
    <output id="score">0</output>
    <button id="reset" onclick="document.querySelector('#score').textContent='0'">reset</button>"""
    add = {"click": "#add", "target": "#score", "text": "1"}
    reset = {"click": "#reset", "target": "#score", "text": "0"}
    steps = [{"state": True, "visible": "#board"}, STATE, STABLE, add, reset]
    actions = game_preview.scenarios(json.dumps(steps))

    def check(bad="", operations=actions):
        return game_preview.verify_game(
            {"index.html": html.replace("BAD", bad).encode()}, operations, tmp_path, view, lambda: False
        )

    results = check()
    assert len(results) == 3
    assert all([s["after"] for s in r["steps"]] == ["True", "2", "0", "1", "0"] for r in results)
    with pytest.raises(game_preview.PlayError, match="意外改变"):
        check("setTimeout(()=>document.querySelector('#score').textContent='2', 90)")
    with pytest.raises(game_preview.PlayError, match="操作前状态"):
        check(operations=[add, STABLE, reset])
    with pytest.raises(game_preview.PlayError, match="未观察到预期变化"):
        check(operations=[reset, add])


def test_visual_evidence_bound_to_candidate(tmp_path, monkeypatch):
    view = "390x844-touch"
    for name in (view + "-0", "qa-1-" + view + "-1"):
        Image.new("RGB", (120, 120), "gold").save(tmp_path / (name + ".png"))
    state = {"plan": {"design": "恢复操作"}, "candidate": {"sha256": "version-A"}}
    attempt = {"tests": [{"view": view}, {"view": view, "case": "qa-1", "steps": [{}]}]}
    result = {"blocker": True, "feedback": "操作区域被挡住", "evidence": [view + "-0.png"]}

    def review(prompt, receipt, images):
        assert studio_runs.role.get() == "视觉审查"
        assert len(images) == 2 and all(img["data"] for img in images)
        return json.dumps(result)

    monkeypatch.setattr(game, "ask_pi", review)
    with pytest.raises(game_preview.PlayError, match="被挡住"):
        quality.inspect(tmp_path, state, attempt)
    assert attempt["visual"]["sha256"] == "version-A" and attempt["visual"]["blocker"]
    result["evidence"] = ["missing.png"]
    with pytest.raises(ValueError, match="未提供"):
        quality.inspect(tmp_path, state, attempt)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_fresh_context_drag_hold_and_independent_failure(tmp_path):
    files = {
        "index.html": b"""<meta name="viewport" content="width=device-width,initial-scale=1">
    <button onclick="this.textContent='ok';result.textContent='polluted'">start</button>
    <div id="surface" style="touch-action:none;background:gold;height:200px"></div>
    <p id="result">initial</p><script>
    let point,start,clean;
    surface.onpointerdown=e=>{point=e.clientX;start=performance.now();clean=result.textContent==='initial'};
    surface.onpointerup=e=>{
      if(clean && e.clientX-point>40) result.textContent='drag';
      else if(performance.now()-start>240) result.textContent='hold';
    }</script>"""
    }
    view = {"width": 390, "height": 844, "input": "touch"}
    actions = [{"click": "button", "changed": "button"}]
    cases = [{"steps": [DRAG, HOLD]}]
    result = game_preview.verify_game(files, actions, tmp_path, view, lambda: False, cases=cases)
    assert len(result) == 6
    assert all([s["after"] for s in r["steps"]] == ["drag", "hold"] for r in result if r.get("case"))
    cases[0]["steps"] = [dict(DRAG, text="not-observed")]
    with pytest.raises(game_preview.PlayError, match="qa-1-390x844-touch 第 1 步"):
        game_preview.verify_game(files, actions, tmp_path, view, lambda: False, cases=cases)
    assert (tmp_path / "qa-1-390x844-touch-1-failure.png").is_file()


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_enlarged_control_must_not_hide_its_neighbor(tmp_path):
    html = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <style>button{position:absolute;left:10px;width:80px;height:60px}#b{left:80px}</style>
    <button id=a onclick="this.style.width='WIDTHpx';this.style.zIndex=2;this.textContent='selected'">A</button>
    <button id=b>B</button>"""
    action = {"click": "#a", "changed": "#a", "reachable": "button"}
    steps = game_preview.scenarios(json.dumps([action]), minimum=1)
    view = {"width": 360, "height": 800, "input": "touch"}

    def verify(width):
        files = {"index.html": html.replace("WIDTH", str(width)).encode()}
        return game_preview.verify_game(files, steps, tmp_path, view, lambda: False)

    with pytest.raises(game_preview.PlayError, match="第 2 个目标被遮挡"):
        verify(170)
    assert all(r["steps"][0]["reachable"] == 2 for r in verify(100))
