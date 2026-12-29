"""创游的独立验收只用临时测试页面和离线模型回复。"""

import json
import os

import pytest
from PIL import Image

from pi_factory import creation, game, game_preview, mechanics, quality, studio_runs


def test_mechanics_compose_without_genre_defaults():
    from typing import get_args

    assert set(get_args(mechanics.Mechanism)) == set(mechanics.CATALOG)
    assert list(mechanics.select({})) == ["original"]
    plan = creation.Plan(status="ready", reply="确认", mechanics=["hidden", "turns"])
    assert list(mechanics.select(plan.model_dump())) == ["hidden", "turns"]
    for ref in mechanics.CATALOG.values():
        assert ref["loop"] and ref["states"] and ref["actions"] and ref["end"]
        assert all(lo <= hi for lo, hi in ref["bounds"].values())
        assert all(action and expected for action, expected in ref["replay"])


def test_independent_rules_distinguish_change_from_invariance():
    case = {"name":"开关","covers":["R1","R2","R3"],"steps":[{"click":"button","color":"button"}]*2}
    plan = {"checks":["切换"],"progression":["两格","三格"],"ruleRisks":["禁用时不变化"]}
    expected = quality.requirements(plan)
    rule = dict(kind="boundary", name="禁用时不变化", fn="advance",
                samples=[dict(args=[0,False],expected=0),dict(args=[1,False],expected=1)])
    levels = dict(kind="progression", name="下关", fn="advance",
                  samples=[dict(args=[0,True],expected=1),dict(args=[1,True],expected=2)])
    def validate(*rules):
        return quality.validate(dict(cases=[case],ruleChecks=list(rules)),expected,plan)
    with pytest.raises(game_preview.PlayError, match="boundary"):
        validate(levels)
    with pytest.raises(game_preview.PlayError, match="progression"):
        validate(rule)
    with pytest.raises(game_preview.PlayError, match="不同结果"):
        validate(rule,dict(levels,samples=[dict(args=[0],expected=1),dict(args=[1],expected=1)]))
    with pytest.raises(game_preview.PlayError, match="冲突"):
        validate(rule,dict(levels,samples=[dict(args=[0,False],expected=1),dict(args=[1],expected=2)]))
    suite=validate(rule,levels)
    assert suite["ruleChecks"] == [rule,levels]
    fixed = dict(kind="invariant", name="无关输入不会改变结果", fn="angle",
                 samples=[dict(args=[1,10],expected=0),dict(args=[1,50],expected=0)])
    assert validate(rule,levels,fixed)["ruleChecks"][-1] == fixed
    with pytest.raises(game_preview.PlayError, match="不变量"):
        validate(rule,levels,dict(levels,kind="invariant"))
    with pytest.raises(game_preview.PlayError, match="rules.js"):
        quality.shared_modules(["shared.js","rules.js"],[{"loaded":["shared.js"]}],suite["ruleChecks"])


def test_delta_plan_and_local_check_normalization(monkeypatch):
    base = dict(status="ready",reply="好",intent="点亮",design="可点击",checks=["切换","旧检查"],actions=["click:20:30"])
    delta = dict(status="ready",reply="仅修改按钮",strategy="patch",
                 changes=dict(scope="更改按钮",areas=["interaction"],remove=["旧检查"],checks=["新检查"]))
    def propose(prompt,receipt):
        assert "旧指令" not in prompt and "调大一点" in prompt and "按钮改一下" in prompt
        return json.dumps(delta)
    monkeypatch.setattr(game,"ask_pi",propose)
    messages = [dict(text="旧指令",task="old"),dict(text="按钮改一下"),
                dict(text="调大一点",genre=[],patchBase=base,checkpoint=dict(sourceDesign="旧指令"))]
    plan = creation.propose(messages,"full",{}).model_dump()
    messages[-1]["task"]="new"
    assert creation.patch_text(messages)==["按钮改一下","调大一点"]
    assert plan["checks"]==["切换","新检查"] and base["checks"][-1]=="旧检查"
    first = dict(name="旧路径",steps=[DRAG,HOLD],covers=["R1"])
    previous = dict(cases=[first],requirements={"R1":"切换"})
    state = dict(plan=plan,spec={"brief":"按钮改一下"},regressions=quality.regression_cases(previous,plan))
    quality.inherit_checks(state,dict(acceptance=previous,plan=base))
    steps = [dict(state=True,visible="#a",target="#status",text="准备"),DRAG]
    monkeypatch.setattr(quality,"ask",lambda *args:dict(cases=[dict(name="新路径",covers=["R2"],steps=steps)]))
    receipt = {}
    suite = quality.prepare(state,receipt)
    assert suite["cases"][1]==first and receipt["normalized"]==[[1,1]]
    assert suite["cases"][0]["steps"][:2]==[dict(state=True,visible="#a"),dict(state=True,target="#status",text="准备")]


def test_patch_context_separates_existing_constraints_from_old_assignments():
    base = dict(status="ready",reply="旧答复",intent="修改弹道",design="星空关卡",backlog=["旧待办"],
                checks=["原有操作"],actions=["click:20:30"],levels=[dict(name="关卡",boss=True)],
                progression=["三波"],ruleRisks=["分数边界"],artDirection="保留动态星空")
    delta = dict(status="ready",reply="修复",changes=dict(scope="修复掉帧",areas=["interaction"],
                 checks=["稳定运行"]),artDirection="纯色",levels=[],ruleRisks=[],progression=[])
    plan=creation.apply_changes(base,delta).model_dump()
    assert plan["intent"]=="修复掉帧" and not plan["backlog"] and "旧待办" in plan["checks"]
    assert all(plan[k]==base[k] for k in ("levels","progression","ruleRisks","artDirection"))
    assert base["intent"]=="修改弹道"
    old=dict(plan,intent="历史任务",backlog=["旧指令"])
    actual=quality.formal_plan(old)
    assert actual["intent"]=="修复掉帧" and not actual["backlog"]


def test_rules_must_run_in_game_and_tests():
    inputs = [{"loaded": ["main.js", "game.js"]}, {"loaded": ["game.js"]}]
    assert quality.shared_modules(["game.js", "test-only.js"], inputs) == ["game.js"]
    with pytest.raises(game_preview.PlayError, match="共同"):
        quality.shared_modules(["main.js", "test-only.js"], inputs)


def test_patch_core_target_and_automatic_correction(monkeypatch):
    focus = "第 4 关终局 Boss 出场卡顿"
    plan = dict(checks=["恢复",focus],levels=[],changes=dict(scope=focus,checks=[focus]),ruleRisks=["上限"])
    expected = quality.requirements(plan)
    previous = dict(name="正常操作",covers=["R1"],steps=[DRAG,HOLD])
    manual = dict(covers=["R2"],reason="手感")
    entry = dict(level=4,boss=True,outcome="advance",state=dict(hp=2))
    case = dict(name="目标实战",covers=["R2"],steps=[dict(state=True,visible="#boss"),HOLD],entry=entry)
    for invalid in [[],[dict(case,entry=dict(entry,level=1))],[dict(case,entry=dict(entry,boss=False))]]:
        with pytest.raises(game_preview.PlayError,match="缺少指定关卡"):
            quality.validate(dict(cases=[previous,*invalid],manual=[manual]), expected,plan)
    def rule(kind,fn,values,**extra):
        return dict(kind=kind,fn=fn,name=fn,samples=[dict(args=[i],expected=v) for i,v in enumerate(values)],**extra)
    motion = rule("continuity","position",[1,2,3],maxDelta=2)
    boundary = rule("boundary","limit",[0,1])
    answers = iter([[motion],[boundary,rule("invariant","fixed",[1,2]),motion],[boundary,motion]])
    prompts=[]
    def reply(role,prompt,receipt):
        prompts.append(prompt)
        return dict(cases=[case],ruleChecks=next(answers))
    monkeypatch.setattr(quality,"ask",reply)
    state=dict(plan=plan,spec=dict(brief=focus),retained=dict(cases=[previous],manual=[],ruleChecks=[]))
    receipt={}
    suite=game.corrected("独立测试",receipt,lambda hint:quality.prepare(state,receipt,previous=hint),previous="旧错误")
    assert len(prompts)==3 and "boundary" in prompts[-1] and "第 2 组不变量" in prompts[-1]
    assert quality.patch_cases(plan,suite)[0]["measure"]
    assert "measure" not in suite["cases"][0]
    for invalid in [[boundary],[boundary,rule("continuity","position",[1,2,155],maxDelta=2)]]:
        with pytest.raises(game_preview.PlayError,match="continuity"):
            quality.validate(dict(cases=[previous,case],ruleChecks=invalid),expected,plan)


def test_fast_repeat_does_not_count_as_a_second_change(monkeypatch):
    first = dict(click="#go",target="#score",text="1")
    repeat = dict(first,quick=True)
    reset = dict(click="#reset",target="#score",text="0")
    replies = iter([[first,repeat],[first,repeat,reset]])
    def answer(*args):
        return dict(cases=[dict(name="防重复",covers=["R1"],steps=next(replies))])
    monkeypatch.setattr(quality,"ask",answer)
    state=dict(plan=dict(checks=["禁止重复计分"]),spec=dict(brief="连续点击"))
    receipt={}
    suite=game.corrected("独立测试",receipt,lambda hint:quality.prepare(state,receipt,previous=hint))
    assert len(receipt["corrections"])==1
    assert suite["cases"][0]["steps"]==[first,dict(repeat,stableMs=180),reset]


def test_continuity_assertion_runs_in_node(tmp_path):
    import subprocess
    files={}
    quality.apply_rules(files,[dict(kind="continuity",fn="x",name="衔接",maxDelta=2,
        samples=[dict(args=[n],expected=n) for n in range(3)])])
    path=tmp_path/quality.RULE_FILE
    path.parent.mkdir()
    path.write_bytes(files[quality.RULE_FILE])
    (tmp_path/"dist").mkdir()
    module=tmp_path/"dist/rules.js"
    (tmp_path/"package.json").write_text('{"type":"module"}')
    for code,ok in [("n===2 ? 155 : n",False),("n",True)]:
        module.write_text("export const x=n=>"+code)
        result=subprocess.run(["node","--test",str(path)],capture_output=True)
        assert (result.returncode==0)==ok
        if not ok:
            assert "跨帧跳变" in result.stdout.decode()


def test_patch_remaps_retained_cases_but_does_not_revive_changed_rules(monkeypatch):
    keep = dict(name="连续", covers=["R1"], steps=[DRAG, HOLD], repeat=3)
    old = dict(cases=[keep, dict(keep, covers=["R1","R2"])], requirements={"R1":"拖动","R2":"倒计时"})
    plan = {"checks":["切换","拖动"]}
    preserved = quality.regression_cases(old, plan)
    pending = quality.prior_paths(old, plan)
    assert pending == [dict(case="qa-2",name="连续",changed=["R2"])]
    assert preserved == [dict(keep, covers=["R2"])]
    assert old["cases"][0]["covers"] == ["R1"]
    state = {"spec":{"brief":"移除倒计时"},"plan":plan,"regressions":preserved,"priorPaths":pending}
    fresh = dict(keep, covers=["R1","R2"], repeat=1)
    monkeypatch.setattr(game,"ask_pi",lambda *a: json.dumps({"cases":[fresh]}))
    suite = quality.prepare(state,{})
    assert suite["priorPaths"] == pending
    cases = suite["cases"]
    assert len(cases) == 2 and cases[-1] == preserved[0]
    fresh["repeat"] = 3
    assert quality.prepare(state,{})["cases"] == [fresh]

DRAG = {"drag": "#surface", "at": [0.2, 0.5], "to": [0.8, 0.5], "target": "#result", "text": "drag"}


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_replay_catches_cosmetic_controls_and_late_residue(tmp_path):
    markup = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <div id="board" style="height:40px;background:gold"></div>
    <button id="go" onclick="count++;statusLine.textContent='on';UPDATE">toggle</button>
    <button id="again" onclick="statusLine.textContent='off';board.style.background='gold'">restore</button>
    <output id="statusLine">off</output><script>let count=0</script>"""
    steps = [{"click": "#go", "target": "#statusLine", "text": "on", "effect": "#board"},
             {"click": "#again", "target": "#statusLine", "text": "off", "effect": "#board"}]
    case = dict(name="连续切换", covers=["R1"], steps=steps, repeat=3)
    cases = quality.validate({"cases":[case]}, {"R1":"换色"})["cases"]
    def run(update):
        return game_preview.verify_game(
            {"index.html":markup.replace("UPDATE", update).encode()}, steps, tmp_path,
            {"width":390,"height":844,"input":"touch"}, lambda:False, cases=cases)

    with pytest.raises(game_preview.PlayError, match="状态已改变但游戏区域"):
        run("")
    with pytest.raises(game_preview.PlayError, match="第 3 轮 第 1 步"):
        run("if(count<3)board.style.background='navy'")
    reports = run("board.style.background='navy'")
    assert len(reports) == 6
    for report in reports[1::2]:
        assert report["steps"][-1]["round"] == 3
        assert all(s["changedPixels"] > 100 and s["responseMs"] >= 0 for s in report["steps"])
        sample = report["performance"]
        assert sample["intervals"] > 0 and sample["elapsedMs"] > 0
        assert sample["initialElements"] == sample["finalElements"] > 0
        assert sample["maxGapMs"] > 0 and 0 <= sample["slow"] <= sample["intervals"]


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
        dict(DRAG, outside="top"),
        {"drag": "#pad", "at": [0.2, 0.4], "outside": "wrong", "changed": "#label"},
        dict(DRAG, quick=True),
        dict(HOLD, to=[0.3, 0.4]),
        {"click": "button", "ms": 500, "visible": "main"},
    ],
)
def test_bad_input_action(step):
    with pytest.raises(game_preview.PlayError):
        game_preview.scenarios(json.dumps([step, HOLD]))


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_quick_inputs_and_outside_release(tmp_path):
    html = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <div id="pad" style="touch-action:none;margin:40px;height:160px;background:gold">drag</div>
    <output id="result">idle</output>
    <button id="go" onclick="result.textContent='next';LOCK">go</button>
    <button id="next" onclick="result.textContent='done'">next</button>
    <script>
    pad.onpointerdown=e=>{pad.setPointerCapture(e.pointerId);result.textContent='down'};
    pad.onpointerup=e=>{result.textContent=e.clientX>pad.getBoundingClientRect().right?'outside':'inside'};
    </script>"""
    steps = [{"drag":"#pad", "at":[.3,.3], "outside":"right", "target":"#result", "text":"outside"},
             {"click":"#go", "target":"#result", "text":"next"},
             {"click":"#next", "quick":True, "target":"#result", "text":"done"}]
    actions = game_preview.scenarios(json.dumps(steps))
    view = {"width":360, "height":800, "input":"touch"}

    def verify(lock):
        return game_preview.verify_game({"index.html":html.replace("LOCK",lock).encode()},
                                        actions, tmp_path, view, lambda:False)

    result = verify("")
    assert len(result) == 3 and all(row["steps"][-1]["gapMs"] >= 0 for row in result)
    with pytest.raises(game_preview.PlayError, match="连续操作时目标被遮挡或禁用"):
        verify("next.disabled=true;setTimeout(()=>next.disabled=false,1500)")


STATE = {"state": True, "items": "#board button", "count": 2}
STABLE = {"click": "#locked", "target": "#score", "text": "0", "stableMs": 300}


def test_stable_cannot_reverse_preceding_score():
    with pytest.raises(game_preview.PlayError, match="与上一步结果冲突"):
        game_preview.scenarios(json.dumps([{"click": "#play", "target": "#score", "text": "10"}, STABLE]))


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


def test_qa_recheck_keeps_action_region_and_all_expected_values(monkeypatch):
    steps = [{"click":"#show","changed":"#label"},
             {"click":"#reset","target":"#score","text":"0","effect":"#board"},
             {"state":True,"items":".hidden","count":6}]
    suite = quality.validate({"cases":[{"name":"恢复","covers":["R1"],"steps":steps}]}, {"R1":"恢复"})
    state = {"acceptance":suite, "attempts":[{"error":"qa-1-360x800-touch 第 2 步 操作后未观察到预期变化"}]}
    monkeypatch.setattr(quality, "ask", lambda *args: {"step":3,"reason":"面板归位"})
    receipt = {}
    result = quality.recheck_assertion(state,receipt)["cases"][0]["steps"]
    assert result == [steps[0], {"click":"#reset","effect":"#board","items":".hidden","count":6},
                      {"state":True,"target":"#score","text":"0"}, steps[2]]
    assert receipt["original"] == steps[1] and suite["cases"][0]["steps"] == steps
    monkeypatch.setattr(quality, "ask", lambda *args: {"step":1,"reason":"不能选择非状态步骤"})
    with pytest.raises(ValueError, match="未确认"):
        quality.recheck_assertion(state,{})


def test_visual_severity_and_polish(tmp_path,monkeypatch):
    view = "390x844-touch"
    Image.new("RGB",(45,45),"red").save(tmp_path/(view+"-0.png"))
    state = dict(plan={"design":"控制区"},candidate={"sha256":"a"},attempts=[])
    test = dict(view=view)
    for grade in ("block","polish"):
        attempt = dict(tests=[test])
        state["attempts"].append(attempt)
        monkeypatch.setattr(quality,"ask",lambda *args:dict(blocker=False,severity=grade,feedback="核对",evidence=["s1.jpg"]))
        with pytest.raises(game_preview.PlayError,match="视觉"):
            quality.inspect(tmp_path,state,attempt)
        assert attempt["visual"]["blocker"] == (grade=="block")
    with pytest.raises(game_preview.PlayError,match="未变化"):
        quality.inspect(tmp_path,state,dict(tests=[test]))
    state["candidate"]["sha256"]="b"
    quality.inspect(tmp_path,state,dict(tests=[test]))


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
@pytest.mark.parametrize("engine", ["chromium", pytest.param("webkit", marks=pytest.mark.skipif(
    os.getenv("CHUANGYOU_TEST_WEBKIT") != "1", reason="需要 Playwright WebKit"))])
def test_level_restore_clock_and_real_actions(tmp_path, engine):
    site = {"index.html":b"""<meta name="viewport" content="width=device-width,initial-scale=1">
    <button id="go">go</button><button id="retry">retry</button><output id="value">new</output>
    <script type="module" src="./main.js"></script>""",
    "main.js": b"""let at=1
    export function restoreGame({level,boss,state}) {
      if(!boss||state.hp!==1)return false
      at=level
      setTimeout(()=>value.textContent='boss'+level,1400)
    }
    go.onclick=()=>value.textContent='win'+at
    retry.onclick=()=>value.textContent=value.textContent==='lost'?'again':'lost'
    """}
    step = lambda click,text:dict(click=click,target="#value",text=text)
    actions=[step("#go","win1"),step("#retry","lost")]
    cases=[dict(name="正常开局",steps=actions,covers=["R1"])]
    plan = dict(levels=[dict(boss=True),dict(boss=True)])
    for n in (1,2):
        entry = dict(level=n,boss=True,state=dict(hp=1),advanceMs=1500)
        start = dict(state=True,target="#value",text="boss"+str(n))
        for outcome,steps in [("advance",[step("#go","win"+str(n))]),("retry",[step("#retry","lost"),step("#retry","again")])]:
            cases.append(dict(name=outcome,steps=[start,*steps],entry=dict(entry,outcome=outcome),covers=["R1"]))
    with pytest.raises(game_preview.PlayError,match="第 2 关缺少"):
        quality.validate(dict(cases=cases[:-1]),{"R1":"后续关卡"},plan)
    suite=quality.validate(dict(cases=cases),{"R1":"后续关卡"},plan)
    suite["cases"][-1]["measure"]=True
    tests=game_preview.verify_game(site,actions,tmp_path,dict(width=390,height=844,input="touch"),
                                   lambda:False,cases=suite["cases"],engine=engine)
    measured=[r["scenePerformance"] for r in tests if "scenePerformance" in r]
    assert len(measured)==3 and all(r["intervals"]>0 and r["elapsedMs"]>=3900 for r in measured)
    assert len([r for r in tests if r.get("entry")])==12
    assert {t["steps"][0]["after"] for t in tests if t.get("entry")}=={"boss1","boss2"}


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

    def compare(prompt, receipt, images):
        assert receipt["prototype"]["screenshots"] == ["step-1.png", "step-10.png"]
        assert len(images) == 4
        return json.dumps({**result, "evidence": ["step-10.png"]})

    monkeypatch.setattr(game, "ask_pi", compare)
    state["reference"] = {"sha256": "confirmed"}
    shots = {f"step-{i}.png": (tmp_path / (view + "-0.png")).read_bytes() for i in (1, 9, 10)}
    with pytest.raises(ValueError, match="未提供"):
        quality.inspect(tmp_path, state, attempt, prototype=shots)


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
