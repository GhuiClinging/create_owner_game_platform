"""隔离工程验收，绝不使用实际作品、管理库或模型。"""

import json
import os
from io import BytesIO

import pytest
from PIL import Image

from pi_factory import asset_library, game, game_preview, production_review, quality, worker


def test_patch_comparison_is_bound_to_the_exact_scene_and_source(monkeypatch,tmp_path):
    view = "390x844-touch"
    change = dict(scope="修复第 4 关首领的操作",areas=["interaction"],checks=["第 4 关首领操作"])
    steps = [dict(state=True,visible="#boss"),dict(click="#go",changed="#score")]
    entry = dict(level=4,boss=True,outcome="advance")
    case = dict(name="首领战",steps=steps,entry=entry,covers=["R1"])
    plan = dict(changes=change,invariants=["保留动态背景"])
    state = dict(spec={"brief":"只修复操作"},plan=plan,acceptance=dict(
        requirements={"R1":change["checks"][0]},cases=[case]),baseline={"sha256":"a"},
        source={"sha256":"b"},candidate={"sha256":"c"})
    before = {"src/main.ts":b"const t=0","assets/bg.png":b"image"}
    after = dict(before, **{"src/main.ts":b"const t=1"})
    prior = dict(status="preview_ready",plan=dict(progression=["四关后结算"],intent="旧任务描述"))
    state["acceptance"]["ruleChecks"] = [dict(kind="boundary",name="无关输入不影响速度")]
    for name in [f"{view}-0.png",f"qa-1-{view}-0.png",f"qa-1-{view}-2.png"]:
        Image.new("RGB",(40,60),"red").save(tmp_path/name)
    old = {f"{view}-0.png":(tmp_path/f"{view}-0.png").read_bytes()}
    perf = dict(intervals=240,maxGapMs=19,slow=0)
    test = dict(case="qa-1",view=view,entry=entry,steps=[dict(action=x) for x in steps],scenePerformance=perf)
    attempt = dict(tests=[dict(view=view),test])
    answers = []
    def inspect(role,prompt,receipt,images):
        assert len(images)==4 and "const t=0" in prompt and "const t=1" in prompt
        assert "四关后结算" in prompt and "保留动态背景" in prompt and "旧任务描述" not in prompt
        assert "无关输入不影响速度" in prompt
        return answers.pop(0)
    monkeypatch.setattr(quality,"ask",inspect)
    def check():
        production_review.compare_patch(state,attempt,prior,before,after,old,tmp_path)
    with pytest.raises(game_preview.PlayError,match="恢复原有素材"):
        production_review.patch_diff(before,{**after,"assets/bg.png":b"missing"},change)
    test["entry"]=dict(entry,level=2)
    with pytest.raises(game_preview.PlayError,match="不一致"):
        check()
    test["entry"]=entry
    perf["maxGapMs"]=500
    with pytest.raises(game_preview.PlayError,match="卡顿"):
        check()
    perf["maxGapMs"]=19
    perf.update(elapsedMs=4000,intervals=95)
    test["baselinePerformance"]=dict(perf,intervals=240)
    with pytest.raises(game_preview.PlayError,match="帧率明显下降"):
        check()
    perf["intervals"]=235
    verdict = dict(scope=True,preserved=True,verified=["R1"],feedback="动画与按键已复核")
    for invalid in [dict(verdict,scope=False),dict(verdict,preserved=False),dict(verdict,verified=[])]:
        answers.append(invalid)
        with pytest.raises(game_preview.PlayError,match="改稿复核未通过"):
            check()
        assert not attempt["comparison"].get("passed")
    answers.append(verdict)
    check()
    assert attempt["comparison"]["passed"] and attempt["comparison"]["source"]=="b"


def test_original_and_confirmed_prototype(monkeypatch, tmp_path):
    plan = dict(checks=["点亮"], commitments=["点亮", "恢复"], exclusions=["倒计时"],
                suggestions=["以后再加成就"])
    buf = BytesIO()
    Image.new("RGB", (20,20), "red").save(buf, "PNG")
    prototype = {"brief.json": json.dumps({"plan":{"design":"old"}}).encode(),
                 "start.png": buf.getvalue(), "index.html": b"private-html"}
    state = dict(spec={"brief":"点亮后可复原"}, reference={"sha256":"old-digest"}, plan=plan)
    plan.update(design="点亮", prototype="临时造型", actions=["click:90:80"])
    def ask(prompt, receipt, images=None):
        assert "点亮后可复原" in prompt and "private-html" not in prompt
        assert "临时造型" not in prompt and "click:90:80" not in prompt
        if prompt.startswith(quality.VISUAL):
            assert len(images) == 2 and images[1]["mimeType"] == "image/jpeg"
            assert "start.png" in prompt
            return json.dumps(dict(blocker=False,feedback="符合玩法",evidence=["s1.jpg"]))
        assert not images and "start.png" not in prompt
        return json.dumps({"cases":[{"name":"点亮复原","covers":["R1","R2"],
                                     "steps":[{"click":"button","color":"button"}]*2}],
                           "manual":[{"covers":["R3"], "reason":"检查整局无倒计时"}]})
    monkeypatch.setattr(game, "ask_pi", ask)
    receipt = {}
    suite = quality.prepare(state, receipt)
    assert suite["requirements"] == {"R1":"点亮", "R2":"恢复", "R3":"排除项 · 倒计时"}
    assert "prototype" not in receipt
    (tmp_path/"desktop-0.png").write_bytes(buf.getvalue())
    attempt = dict(tests=[{"view":"desktop"}])
    state["candidate"] = {"sha256":"new"}
    quality.inspect(tmp_path, state, attempt, prototype=prototype)
    assert attempt["visual"]["prototype"] == {"sha256":"old-digest", "screenshots":["start.png"]}
    assert attempt["visual"]["evidence"] == ["desktop-0.png"]


def test_preserve_defect_replay():
    actions = [{"click":"#a","color":"#a"}, {"click":"#b","color":"#a"}]
    attempt = {"number":1, "step":"preview"}
    attempt["defect"] = production_review.defect(
        attempt, {"source":{"sha256":"old"}}, "390x844-touch 第 2 步 未观察到预期变化", actions)
    issue = attempt["defect"]
    assert issue["screenshots"] == ["390x844-touch-2-failure.png"]
    assert issue["owner"] == "交互设计" and issue["source"] == "old"
    assert not production_review.repair_cases([attempt],actions,None)
    assert production_review.repair_cases([attempt],actions[::-1],None) == [{"steps":actions,"repeat":1}]
    suite = {"cases":[dict(steps=actions,repeat=3)]}
    attempt["defect"] = production_review.defect(attempt,{"acceptance":suite},
        "qa-1-360x800-touch 第 3 轮 第 1 步 失败", actions)
    assert attempt["defect"]["screenshots"] == ["qa-1-360x800-touch-5-failure.png"]
    assert production_review.repair_cases([attempt],actions,None)[0]["repeat"] == 3
    assert not production_review.repair_cases([attempt],actions,suite)


def test_legacy_unreached_tail_and_indirect_feedback(monkeypatch):
    steps = [{"click":"#open","visible":"#modal"}, {"click":"#return","changed":"#timer"}]
    legacy = [*steps, {"state":True,"target":"#debug","text":"unused"}]
    first = dict(case="开发自测", position=2, actions=legacy, reason="操作后未观察到预期变化")
    attempts = [dict(defect=first),dict(defect=dict(case="qa-2",position=3,actions=legacy))]
    fixture = {"name":"返回","steps":[steps[0],dict(steps[1], effect="#map")],"repeat":2}
    suite = dict(cases=[fixture],requirements={"R1":"关闭后返回游戏"})
    extra = production_review.repair_cases(attempts,[],suite)
    assert extra == [dict(steps=steps,repeat=1)]
    assert len(first["actions"]) == 3
    assert production_review.defect({"step":"selftest","number":1},{},
                                    "390x844-touch 第 2 步 失败",legacy)["actions"] == steps
    state = dict(attempts=attempts,acceptance=suite)
    receipt = {}
    with monkeypatch.context() as m:
        m.setattr(quality,"ask",lambda *a:dict(decisions=[dict(panel="#other",reason="不存在")]*2))
        with pytest.raises(ValueError,match="操作反馈复核无效"):
            quality.review_feedback(state, receipt, extra)
        assert "changed" in fixture["steps"][1]
        replies = iter([{}, dict(decisions=[dict(panel="#modal",reason="操作关闭面板，计时器不保证变化")]*2)])
        m.setattr(quality,"ask",lambda *a:next(replies))
        quality.review_feedback(state, receipt, extra)
        assert "feedbackCorrection" in receipt
    assert fixture["steps"][1]==dict(click="#return",hidden="#modal",effect="#map")
    assert fixture["repeat"]==2
    assert extra[0]["steps"][1]==dict(click="#return",hidden="#modal")
    attempts.append(receipt)
    repeated = production_review.repair_cases(attempts,[],suite)
    quality.review_feedback(state, {}, repeated)
    assert repeated == extra
    assert "changed" in first["actions"][1]


def test_resume_requires_exact_source_site_tests_and_evidence(monkeypatch,tmp_path):
    from pi_factory import engineering, project_storage
    site = {"index.html":b"ok","main.js":b"ok"}
    src = dict(number=4,snapshot="a"*32,sha256="src")
    web = game_preview.fingerprint(site)
    last = dict(number=5,step="preview",status="failed",error="声音试听未完成，请检查渠道与用量后重试",
                metrics={"build":{"tested":["main.js"]}},audioReview={"sha256":web,"metrics":{"duration":1}},
                sharedModules=["main.js"],tests=[])
    state = dict(source=src,candidate=dict(number=5,sha256=web),
                 attempts=[dict(checkpoints=[dict(source=src)]),last])
    monkeypatch.setattr(project_storage,"site",lambda folder:site)
    assert engineering.previous_build(tmp_path,state,last,src)==(site,["main.js"])
    assert not engineering.previous_build(tmp_path,state,last,dict(src,sha256="changed"))
    assert not engineering.previous_build(tmp_path,state,dict(last,repairable=True),src)
    assert not engineering.previous_build(tmp_path,state,dict(last,number=4),src)
    site["main.js"]=b"changed"
    assert not engineering.previous_build(tmp_path,state,last,src)
    view = dict(width=390,height=844,input="touch")
    actions = [dict(click="#reset",changed="#result")]
    cases = [dict(steps=actions,repeat=2)]
    evidence = {}
    for (w,h,touch),(case,steps,n) in game_preview.replay_matrix(view,actions,cases):
        label = f"{w}x{h}-{'touch' if touch else 'mouse'}"
        last["tests"].append(dict(view=label,case=case,steps=[dict(action=x) for x in steps*n]))
        prefix = f"{case}-{label}" if case else label
        for i in range(len(steps)*n+1):
            evidence[f"{prefix}-{i}.png"]=b"image"
    monkeypatch.setattr(project_storage,"evidence",lambda folder:evidence)
    restore = engineering.previous_playback
    assert not restore(tmp_path,last,view,actions,cases)
    evidence["audio-sample.wav"]=b"wav"
    assert restore(tmp_path,last,view,actions,cases)==evidence
    assert not restore(tmp_path,last,view,actions,[dict(steps=actions,repeat=1)])
    assert not restore(tmp_path,last,view,[dict(click="#other")],cases)
    assert not restore(tmp_path,last,dict(view,width=400),actions,cases)
    evidence.pop("qa-1-390x844-touch-2.png")
    assert not restore(tmp_path,last,view,actions,cases)


def test_resume_audio_requires_same_checkpoint_and_stage():
    from pi_factory.engineering import resume_audio
    files = {"src/main.ts":b"draft"}
    digest = game_preview.fingerprint(files)
    state = dict(source={"sha256":digest}, soundPlan={"effects":["hit"]})
    issue = dict(step="audio",source=digest)
    assert resume_audio(state,{},issue,files)
    assert resume_audio(state,dict(step="code",audioInProgress=True),None,files)
    assert not resume_audio(state,{},dict(issue,step="preview"),files)
    assert not resume_audio(state,{},dict(issue,source="old"),files)
    assert not resume_audio(state,{},issue,{"src/main.ts":b"other"})
    assert not resume_audio(dict(state,soundPlan=None),{},issue,files)


def test_verdict_corrects_only_invalid_evidence(monkeypatch):
    from pi_factory import studio_runs
    prompts = []
    def answer(role, prompt, receipt, images):
        prompts.append(prompt)
        receipt["usage"] = len(prompts)
        return dict(feedback="按钮被挡", blocker=True, evidence=["invalid-secret" if len(prompts)==1 else "s1.jpg"])
    monkeypatch.setattr(quality, "ask", answer)
    receipt = {}
    verdict = quality.verdict("视觉审查","test",receipt,[],"无效",labels={"s1.jpg":"frame.png"})
    assert verdict.blocker and verdict.evidence == ["frame.png"]
    assert len(prompts)==2 and "invalid-secret" not in prompts[-1]
    assert receipt["correction"]["usage"] == 1 and receipt["usage"] == 2
    def interrupt(*args):
        raise studio_runs.BudgetError("预算")
    monkeypatch.setattr(quality,"ask",interrupt)
    with pytest.raises(studio_runs.BudgetError):
        quality.verdict("视觉审查","test",{},[],"无效")


def test_sound_retry_uses_same_checkpoint_without_repeating_untrusted_output(monkeypatch):
    from types import SimpleNamespace
    cfg = SimpleNamespace(music_models=[], music_max_seconds=15, local_sfx=True, sfx_max_seconds=4)
    dev = SimpleNamespace(project="sample", library=SimpleNamespace(search=lambda *a,**kw:{"items":[]}))
    state = dict(spec={"brief":"无配乐"}, plan={}, attempts=[])
    trial = dict(details={"sha256":"draft"},content=[])
    receipt = {}
    monkeypatch.setattr(game, "ask_pi", lambda *a: "invalid result")
    with pytest.raises(ValueError,match="格式有误"):
        quality.sound_plan(state,receipt,cfg,trial,dev)
    assert receipt["validationError"] == "JSON" and receipt["formatPosition"]["line"] == 1
    state["attempts"].append(dict(soundBasis=trial["details"],soundDesign=receipt))
    def valid(prompt, *_):
        assert "上次格式错误" in prompt and "invalid result" not in prompt
        return '```JSON\n{"music":"保持静音","effects":[],"checks":["核对"]}\n```'
    monkeypatch.setattr(game, "ask_pi", valid)
    assert quality.sound_plan(state,{},cfg,trial,dev)["effects"] == []


def test_silent_policy_needs_evidence():
    plan = dict(music="保持静音", effects=[])
    trial = dict(details=dict(replay=dict(sound=dict(events=[]))))
    assert quality.silent_trial(plan,trial)
    assert not quality.silent_trial(plan,dict(details={}))
    assert not quality.silent_trial(dict(plan,effects=["点击音"]),trial)
    trial["details"]["replay"]["sound"]["events"].append(dict(kind="start"))
    assert not quality.silent_trial(plan,trial)


def test_transition_review_can_only_insert_existing_reset_or_prove_stability(monkeypatch):
    original = [{"click":"#a","items":".picked","count":1},
                {"state":True,"items":".picked","count":1},
                {"click":"#a","items":".picked","count":1},
                {"click":"#clear","items":".picked","count":0}]
    suite = dict(requirements={"R1":"连续操作"}, manual=[],
                 cases=[dict(name="重开", covers=["R1"],steps=original)])
    state = dict(acceptance=suite,spec=dict(brief="可重复再玩"))
    answer = {"3":{"mode":"reset","step":1,"reason":"非法引用"}}
    monkeypatch.setattr(quality,"ask",lambda *a:answer)
    with pytest.raises(ValueError,match="允许"):
        quality.review_transitions(state,{})
    assert suite["cases"][0]["steps"] == original and "transitionsReviewed" not in state
    answer["3"].update(step=4, reason="先清空再操作")
    attempt = {}
    quality.review_transitions(state,attempt)
    assert suite["cases"][0]["steps"] == original[:2]+[original[-1]]+original[2:]
    assert attempt["transitionReviews"][0]["original"] == original
    assert suite["cases"][0]["covers"] == ["R1"]
    suite["cases"][0]["steps"] = original
    answer["3"] = dict(mode="stable",reason="误触应无效")
    quality.review_transitions(state,{})
    assert suite["cases"][0]["steps"][2] == dict(original[2],stableMs=400)


def test_transition_review_repairs_lost_coverage_before_development(monkeypatch):
    steps = [dict(click="#a",changed="#score"),dict(click="#a",items=".picked",count=1)]
    suite = dict(requirements={"R1":"操作两次"},manual=[],
                 cases=[dict(name="连续操作",steps=steps,covers=["R1"])])
    state = dict(acceptance=suite,spec=dict(brief="操作两次"))
    prompts = []
    def ask(role,prompt,receipt):
        prompts.append(prompt)
        mode = "stable" if len(prompts)==1 else "change"
        return {"2":dict(mode=mode,reason="连续触发")}
    monkeypatch.setattr(quality,"ask",ask)
    quality.review_transitions(state,{})
    assert len(prompts)==2 and "两次真实变化" in prompts[1]
    assert suite["cases"][0]["steps"]==steps


def test_repeat_input_review_is_atomic_and_preserves_failed_path(monkeypatch):
    steps = [{"click": "#a", "changed": "#score"},
             {"click": "#a", "items": ".done", "count": 1},
             {"click": "#reset", "items": ".done", "count": 0}]
    cases = [dict(name=name, covers=["R1"], steps=steps) for name in ("正向", "逆向")]
    suite = dict(requirements={"R1":"去重"}, manual=[], cases=cases)
    state = dict(acceptance=suite, spec=dict(brief="同一项只能点亮一次"))
    answer = {"2":dict(mode="stable", reason="重复输入不计分")}
    replies = iter([answer, {}, {}, {}, answer, answer])
    monkeypatch.setattr(quality,"ask",lambda *args:next(replies))
    failed, retry = {}, {}
    with pytest.raises(ValueError, match="未说明"):
        quality.review_transitions(state, failed)
    assert suite["cases"] == cases and "transitionsReviewed" not in state
    quality.review_transitions(state, retry)
    for item in suite["cases"]:
        assert item["steps"] == [steps[0], dict(steps[1],stableMs=400), steps[2]]
    defect = dict(defect={"case":"qa-1", "actions":steps})
    assert production_review.repair_cases([defect,failed], [], suite)
    assert not production_review.repair_cases([defect,failed,retry], [], suite)


def test_no_reset_in_quick_input_and_restore_old_review(monkeypatch):
    first = dict(click="#use",target="#left",text="1")
    empty = dict(first,text="0")
    steps = [first,dict(first,quick=True),empty,dict(empty,quick=True)]
    bad = [first,dict(steps[1],stableMs=180),empty,first,steps[3]]
    case = dict(name="消耗后不重复扣除",covers=["R1"],steps=steps)
    suite = dict(cases=[case],requirements={"R1":"耗尽不变"},manual=[])
    state = dict(acceptance=suite,spec={"brief":"连续点击"})
    monkeypatch.setattr(quality,"ask",lambda *args:pytest.fail("同控件重复输入不必重新推理"))
    quality.review_transitions(state,{})
    expected = suite["cases"][0]["steps"]
    assert expected==[first,dict(steps[1],stableMs=180),empty,dict(steps[3],stableMs=180)]
    suite["cases"][0]["steps"]=bad
    review = dict(case=1,applied=True,original=steps,revised=bad,
                  decisions=[dict(position=2,mode="stable"),dict(position=4,mode="reset")])
    issue = dict(case="qa-1",actions=bad,position=4)
    attempt = {}
    state["attempts"] = [dict(transitionReviews=[review],defect=issue),dict(defect=issue),attempt]
    assert production_review.repeated_failure(state["attempts"], issue)
    quality.restore_quick_checks(state,attempt)
    assert production_review.replaced_check(issue, state["attempts"], suite)
    assert not production_review.replaced_check(dict(issue,entry={"level":2}), state["attempts"], suite)
    assert suite["cases"][0]["steps"]==expected
    assert not production_review.repair_cases(state["attempts"],[],suite)
    assert review["revised"]==bad and not production_review.repeated_failure(state["attempts"],dict(issue,position=3))


def test_download_retries_only_truncated_read_and_rejects_mismatched_package(tmp_path,monkeypatch):
    from http.client import IncompleteRead
    from tools import verify_studio_delivery as delivery
    key = "f"*32
    project = dict(revision=1, messages=[dict(task=key,ai=dict(kind="project",stage="ready",authorization="full"))],
                   versions=[dict(id=key,evidence=[],downloads={"source":"0"*64})])
    requests = []
    def get(request, timeout):
        requests.append(request.full_url)
        if len(requests)==1:
            return BytesIO(json.dumps(project).encode())
        if len(requests)==2:
            raise IncompleteRead(b"part", 12)
        return BytesIO(b"wrong archive")
    monkeypatch.setattr(delivery, "urlopen", get)
    with pytest.raises(ValueError, match="交付记录"):
        delivery.verify("http://127.0.0.1:8765",key,tmp_path/"proof")
    assert len(requests)==3 and requests[1]==requests[2] and requests[-1].endswith("/download/source")
    assert not (tmp_path/"proof"/"source.zip").exists()


def test_blocked_versions_survive_recheck_and_dont_confuse_stale_feedback():
    state = dict(visualBlocks=["older"], attempts=[
        {"reviews":[dict(sha256="stale",stale=True,blocker=True)]},
        {"supervisorBlock":"blocked-source", "visual":dict(sha256="bad-ui",blocker=True)},
        {"audioReview":dict(sha256="bad-audio",blocker=True)},
        {"visual":dict(sha256="different",blocker=False)}])
    assert production_review.unresolved(state,"supervisor") == ["blocked-source"]
    assert production_review.unresolved(state,"audioReview") == ["bad-audio"]
    assert production_review.unresolved(state,"visual") == ["bad-ui","older"]


def test_delivery_checks_screenshot_budget_separately(monkeypatch):
    from pi_factory.delivery_web import archive
    from tools.verify_studio_delivery import read_delivery
    contents = {"index.html":b"main", "screenshots/qa-1-390x844-touch-1.png":b"image"}
    raw = archive(contents)
    assert read_delivery(raw, "source") == {"index.html":b"main"}
    assert read_delivery(raw, "web") == contents
    monkeypatch.setattr(game_preview,"SCREENSHOT_LIMIT",4)
    with pytest.raises(ValueError,match="复验容量"):
        read_delivery(raw,"source")


def test_recheck_must_prove_neighbor_changes_and_original_value_before_and_after(monkeypatch):
    status = {"state":True,"target":"#message","text":"已达上限"}
    previous = {"state":True,"items":".chosen","count":2}
    steps = [{"click":"#pair","items":".chosen","count":2},
             {"click":"#extra","items":".chosen","count":2}, status]
    case = dict(name="不可多选",covers=["R1"],steps=steps)
    state = dict(acceptance=dict(requirements={"R1":"最多两项"},cases=[case],manual=[]),
                 attempts=[dict(error="qa-1-390x844-touch 第 2 步 操作后未观察到预期变化")])
    monkeypatch.setattr(quality,"ask",lambda *args:{"step":3,"reason":"多选时应有提示"})
    changed = quality.recheck_assertion(state,{})["cases"][0]["steps"]
    assert changed == [steps[0],previous,{"click":"#extra","target":"#message","text":"已达上限"},previous,status]
    assert case["steps"] == steps and len(steps)==3
    state["regressions"] = [case]
    monkeypatch.setattr(quality,"ask",lambda *a:pytest.fail("不得重新解释已有回归步骤"))
    quality.review_transitions(state,{})


def test_sound_verdict_keeps_long_feedback_and_redacts_invalid_result(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from pi_factory import sound_review
    monkeypatch.setattr(sound_review,"montage",lambda *a:[])
    state = dict(candidate={"sha256":"web"},attempts=[])
    cfg = SimpleNamespace(audio_review_model="",sound_design=True)
    attempt = dict(tests=[{"sound":{"events":[]}}])
    verdict = dict(feedback="核对时间线"*150,blocker=False,evidence=["重开"])
    monkeypatch.setattr(quality,"ask",lambda *a:verdict)
    quality.review_sound(tmp_path,state,attempt,cfg,False)
    assert attempt["audioReview"]["feedback"] == verdict["feedback"]
    verdict["feedback"] = {"invalid":"不应回显"}
    with pytest.raises(ValueError,match="^声音设计自动纠正已用尽（共 3 次），声音验收未返回有效结论$"):
        quality.review_sound(tmp_path,state,attempt,cfg,False)


def test_repair_advice_restores_role_and_only_reads_bound_images(tmp_path,monkeypatch):
    from pi_factory import studio_runs, studio_review, project_storage
    data = BytesIO()
    Image.new("RGB",(40,60),"blue").save(data,"PNG")
    monkeypatch.setattr(project_storage,"evidence",lambda p:{"failure.png":data.getvalue(),"other.png":b"bad"})
    before = studio_runs.role.get()
    def advise(prompt, receipt, images):
        assert studio_runs.role.get()=="交互设计"
        assert len(images)==1 and "failure.png" in prompt and "other.png" not in prompt
        assert not game.cancel_requested.get()()
        return "修复相邻控件命中"
    monkeypatch.setattr(game,"ask_pi",advise)
    result=studio_review.repair_advice(tmp_path,dict(plan={}),dict(owner="交互设计",screenshots=["failure.png"]),lambda:False)
    assert result["feedback"]=="修复相邻控件命中" and studio_runs.role.get()==before


def test_team_retries_only_missing_reviews_for_same_design(monkeypatch):
    import threading
    from pi_factory import studio_review
    barrier = threading.Barrier(len(studio_review.ROLES), timeout=5)
    calls = []
    def advise(role, data, stop):
        calls.append(role)
        if len(calls) <= len(studio_review.ROLES):
            barrier.wait()
            if role == "交互设计":
                raise ValueError("缺少交互建议")
        return dict(feedback=role)
    monkeypatch.setattr(studio_review, "advise", advise)
    state = dict(plan={}, spec={"brief":"调整手势"})
    with pytest.raises(ValueError, match="缺少交互建议"):
        studio_review.prepare_team(state,{},lambda:False,lambda:None)
    assert set(state["partialDesign"]) == set(studio_review.ROLES) - {"交互设计"}
    studio_review.prepare_team(state,{},lambda:False,lambda:None)
    assert set(state["designNotes"]) == set(studio_review.ROLES)
    assert len(calls) == len(studio_review.ROLES)+1 and calls[-1]=="交互设计"
    assert "partialDesign" not in state


def test_summary_distinguishes_missing_unused_loaded_and_played():
    dev = worker.Worker()
    dev.checkpoint({"toolName":"project_image", "result":{"details":{"attempts":[]}}})
    dev.checkpoint({"toolName":"project_video", "isError":True})
    dev.checkpoint({"toolName":"project_sound_effect",
                    "result":{"details":{"asset":{"sha256":"old","path":"assets/old.wav"}}}})
    site = {"assets/loaded.webp":b"test","assets/unused.png":b"unused","assets/note.mp3":b"heard"}
    sha = asset_library.digest(b"heard")
    state = dict(spec={},mediaEvents=dev.media_events,generated={sha:"library/123"},editedAssets=[sha])
    tests = [dict(view="phone",loaded=["assets/loaded.webp","assets/note.mp3"],
                  media=[dict(path="assets/note.mp3",event="play"),dict(path="assets/unused.png",event="draw")])]
    report = production_review.media_report(state,site,tests)
    assert report["tools"]["配乐"] == "未请求" and "失败 1 次" in report["tools"]["视频"]
    rows = {r["file"]:r for r in report["files"]}
    assert "仅加载" in rows["assets/loaded.webp"]["status"]
    assert "未观察" in rows["assets/unused.png"]["status"]
    assert rows["assets/old.wav"]["status"] == "未进入成品"
    assert rows["assets/note.mp3"]["status"] == "已启动播放"
    assert "剪辑" in rows["assets/note.mp3"]["origin"]


def test_planned_media_requires_matching_observed_asset(tmp_path, monkeypatch):
    from zipfile import ZipFile
    from pi_factory import delivery_web, project_storage
    dev = worker.Worker()
    path = "assets/background.webp"
    asset = {"sha256": asset_library.digest(b"image"), "path": path}
    dev.checkpoint({"toolName":"asset_import", "result":{"details":{"asset":asset, "label":"背景"}}})
    state = dict(spec={"brief":"场景"}, mediaEvents=dev.media_events,
                 plan=dict(intent="体验",design="画面",mediaPlan=[
                     dict(use="背景",source="library",reason="复用场景"),
                     dict(use="按钮",source="library",reason="统一风格")]))
    sample = dict(view="phone",loaded=[path],media=[])
    def plan():
        return production_review.media_report(state,{path:b"image"},[sample])["plan"]
    assert not plan()[0]["observed"]
    sample["media"].append(dict(path=path,event="draw"))
    assert plan()[0]["observed"] == [path] and not plan()[1]["observed"]
    state["attempts"] = [dict(metrics={},tests=[],media=production_review.media_report(state,{path:b"image"},[sample]))]
    bundles = {}
    monkeypatch.setattr(project_storage, "put", lambda key, data: bundles.update({key.split("/")[-1]: data}))
    delivery_web.package(tmp_path,state,{}, {path:b"image"})
    with ZipFile(BytesIO(bundles["source.zip"])) as archive:
        assert "复用场景" in archive.read("GAME_DESIGN.md").decode()
        assert "背景 · 已观察到使用" in archive.read("TEST_REPORT.md").decode()
        assert "按钮 · 未取得对应使用证据" in archive.read("TEST_REPORT.md").decode()


@pytest.mark.parametrize("change", [{"persistMs":True},{"persistMs":99},{"persistMs":5001},
                                    {"stableMs":300},{"state":True}])
def test_persist_requires_a_real_change(change):
    step = dict(click="#show", visible="#tip", persistMs=600)
    with pytest.raises(game_preview.PlayError):
        game_preview.scenarios(json.dumps([{**step,**change}]),minimum=1)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_quick_input_keeps_the_actual_effect_frame(tmp_path):
    markup = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <div id="strip" style="width:90px;height:50px;background:gold"></div>
    <button id="go" onclick="strip.style.background='red';this.textContent='red'">go</button>
    <button id="nextBtn" onclick="strip.style.background='blue';this.textContent='blue'">next</button>"""
    steps = [{"click":"#go","effect":"#strip","target":"#go","text":"red"},
             {"click":"#nextBtn","quick":True,"target":"#nextBtn","text":"blue"}]
    results = game_preview.verify_game({"index.html":markup.encode()}, steps, tmp_path,
        {"width":390,"height":844,"input":"touch"},lambda:False)
    for result in results:
        assert result["steps"][0]["changedPixels"] > 100
        assert result["steps"][1]["releaseGapMs"] >= result["steps"][1]["gapMs"] >= 0
        for i, color in enumerate(((255,0,0),(0,0,255)),1):
            with Image.open(tmp_path/f"{result['view']}-{i}.png") as frame:
                assert frame.getpixel((30,30))[:3] == color


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_opening_counters_share_one_frame_without_skipping_actions(tmp_path):
    markup = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <button id="go" onclick="this.textContent=this.textContent==='ready'?'playing':'ready'">ready</button>
    <div id="score">loading</div><script>setTimeout(()=>score.textContent='0',80);
    setTimeout(()=>score.textContent='5',450)</script>"""
    initial = [{"state":True,"visible":"#go"},{"state":True,"items":"button","count":1}]*4
    initial.append({"state":True,"target":"#score","text":"0"})
    clicks = [{"click":"#go","changed":"#go"}]*2
    files = {"index.html":markup.encode()}
    view = {"width":390,"height":844,"input":"touch"}
    results = game_preview.verify_game(files,initial+clicks,tmp_path,view,lambda:False)
    for result in results:
        steps = result["steps"]
        assert len(steps)==11 and all(s["openingFrame"] for s in steps[:9])
        assert len({s["captured"] for s in steps[:9]})==1
        assert [s["after"] for s in steps[8:]]==["0","playing","ready"]
        assert (tmp_path/(result["view"]+"-9.png")).read_bytes()==(tmp_path/(result["view"]+"-0.png")).read_bytes()
    with pytest.raises(game_preview.PlayError,match="第 2 步"):
        game_preview.verify_game(files,[initial[0],dict(initial[-1],text="999")]+clicks,tmp_path,view,lambda:False)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_quick_lock_then_normal_input(tmp_path):
    markup = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <button id="go">go</button><button id="hint">idle</button><span id="fx">.</span>
    <script>
    let locked = false
    fx.animate([{opacity:1},{opacity:0.8}],{duration:1500,iterations:Infinity})
    go.onclick = () => {
      locked = true
      go.textContent = "started"
      go.animate([{opacity:1},{opacity:0.8}],650).finished.then(() => locked = false)
    }
    hint.onclick = () => { if (!locked) hint.textContent = "shown" }
    </script>"""
    steps = [{"click":"#go","target":"#go","text":"started"},
             {"click":"#hint","quick":True,"stableMs":120,"target":"#hint","text":"idle"},
             {"click":"#hint","target":"#hint","text":"shown"}]
    results = game_preview.verify_game({"index.html":markup.encode()}, steps, tmp_path,
        {"width":390,"height":844,"input":"touch"},lambda:False)
    for result in results:
        assert 0 < result["steps"][1]["settleMs"] < 1000
        assert result["steps"][1]["after"] == "idle"
        assert result["steps"][2]["after"] == "shown"


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_quick_failure_measures_actual_release_after_hold(tmp_path):
    markup = b"""<button id="go" onclick="this.textContent+='!'">go</button>"""
    steps = [{"click":"#go","changed":"#go"},
             {"hold":"#go","ms":160,"quick":True,"stableMs":100,"target":"#go","text":"go!"}]
    with pytest.raises(game_preview.PlayError, match="操作后状态意外改变") as exc:
        game_preview.verify_game({"index.html":markup},steps,tmp_path,
            {"width":1280,"height":720,"input":"mouse"},lambda:False)
    import re
    times = re.search(r"按下 (\d+) ms，释放 (\d+) ms", str(exc.value))
    assert times and int(times[2]) - int(times[1]) >= 150


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_scene_replacement_checks_pixels_in_original_region(tmp_path):
    markup = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <div id="old" style="height:80px;background:gold"></div>
    <div id="nextScene" hidden style="height:80px;background:COLOR"></div>
    <button id="go" onclick="old.remove();nextScene.hidden=false">go</button>
    <button id="done" onclick="this.textContent='ok'">finish</button>"""
    def run(color):
        return game_preview.verify_game(
            {"index.html":markup.replace("COLOR",color).encode()},
            [{"click":"#go","visible":"#nextScene","effect":"#old"},{"click":"#done","changed":"#done"}],
            tmp_path,{"width":390,"height":844,"input":"touch"},lambda:False)
    with pytest.raises(game_preview.PlayError,match="未观察到画面变化"):
        run("gold")
    assert all(r["steps"][0]["replacedRegion"]["height"] == 80 for r in run("navy"))


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_actual_feedback_media_and_disabled_input(tmp_path):
    html = """<meta name="viewport" content="width=device-width,initial-scale=1">
    <img src="assets/show.svg"><img hidden src="assets/hidden.svg">
    <button id="show" onclick="tip.hidden=false;setTimeout(()=>tip.hidden=true,DELAY)">show</button>
    <button id="off" disabled>off</button><output id="tip" hidden>ready</output>
    <button id="reset" onclick="this.textContent='again'">reset</button>"""
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="45" height="32"><circle r="22"/></svg>'
    def run(delay):
        site = {"index.html":html.replace("DELAY",str(delay)).encode(), "assets/show.svg":svg, "assets/hidden.svg":svg}
        steps = [{"click":"#show","visible":"#tip","persistMs":400},
                 {"click":"#off","target":"#tip","text":"ready","stableMs":100},
                 {"click":"#reset","target":"#reset","text":"again"}]
        return game_preview.verify_game(site,steps,tmp_path,{"width":390,"height":844,"input":"touch"},lambda:False)
    with pytest.raises(game_preview.PlayError,match="提示过早"):
        run(130)
    for test in run(5000):
        assert "assets/hidden.svg" in test["loaded"]
        assert test["media"] == [{"path":"assets/show.svg","event":"display"}]
        assert test["steps"][0]["persistMs"] == 400


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要浏览器")
def test_soak_checks_delivery_and_continuous_replay(tmp_path):
    from pi_factory.delivery_web import archive
    from tools.soak_studio_delivery import soak

    site = {"index.html": b"""<meta name="viewport" content="width=device-width,initial-scale=1">
    <style>#cover,#covered {position:absolute;left:90px;top:0;width:90px;height:50px;background:red}</style>
    <button id="covered">cover</button><div id="cover"></div>
    <button id="go" onclick="this.textContent=this.textContent==='a'?'b':'a'">a</button>"""}
    actions = [dict(click="#go", target="#go", text=letter) for letter in "ba"]
    case = dict(steps=actions,repeat=2)
    records = game_preview.verify_game(site, actions, tmp_path,
        {"width":390,"height":844,"input":"touch"},lambda:False,cases=[case])
    assert records[1]["continuousRounds"] == 2
    notes = records[0]["layout"]["390x844-touch-0.png"]
    assert any(n["control"]=="covered" and "取样点均不可命中" in n["issues"] for n in notes)

    def deliver(steps):
        suite = dict(cases=[dict(steps=steps,repeat=2)])
        (tmp_path/"web.zip").write_bytes(archive(site))
        (tmp_path/"source.zip").write_bytes(archive({"acceptance.json":json.dumps(suite).encode()}))
        (tmp_path/"verification.json").write_text(json.dumps(
            dict(web=game_preview.fingerprint(site),acceptance=suite)))

    deliver(actions)
    report = soak(tmp_path,tmp_path/"ok",case=1,seconds=1,collect=True)
    assert report["passed"] and report["rounds"] >= 2 and report["performance"]["elapsedMs"] >= 1000
    assert report["samples"][-1]["heapBytes"] > 0 and report["samples"][-1]["afterGC"]
    with pytest.raises(ValueError,match="不匹配"):
        soak(tmp_path,tmp_path/"missing",case=2,seconds=1)
    deliver([dict(state=True,target="#go",text="a"),actions[0]])
    with pytest.raises(game_preview.ContinuousError,match="第 1 步"):
        soak(tmp_path,tmp_path/"bad",case=1,seconds=1)
    failure=json.loads((tmp_path/"bad/soak.json").read_bytes())
    assert not failure["passed"] and failure["rounds"] == 1 and failure["step"] == 1
    assert (tmp_path/"bad/failure.png").is_file()
    (tmp_path/"web.zip").write_bytes(archive({"index.html":b"modified"}))
    with pytest.raises(ValueError,match="Web 包"):
        soak(tmp_path,tmp_path/"wrong",case=1,seconds=1)


@pytest.mark.skipif(os.getenv("LINKCAT_TEST_BROWSER") != "1", reason="需要 Chrome")
def test_blind_review_separates_ratings_and_sandboxed_game(tmp_path):
    from playwright.sync_api import sync_playwright
    from tools import review_studio_delivery as review

    shot = BytesIO()
    Image.new("RGB",(64,64),"blue").save(shot,"PNG")
    site = {"index.html": b'<button onclick="this.textContent=123">play</button><script type="module" src="main.js"></script>',
            "main.js":b"document.querySelector('button').textContent='ready'"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
        page = review.open_sample(browser,site,{"0.png":shot.getvalue()},1,3)
        assert page.locator("iframe").count()==0 and page.locator("#play").is_disabled()
        assert page.locator("img").evaluate("async e=>{await e.decode();return e.naturalWidth}")==64
        for name in ("goal","art"):
            page.locator(f"[name={name}]").select_option("合格")
        page.locator("#play").click()
        frame = page.frame_locator("iframe")
        frame.get_by_text("ready").click(timeout=5000)
        assert frame.locator("button").inner_text()=="123"
        assert page.locator("iframe").evaluate("el=>el.contentDocument===null")
        page.locator("#save").click()
        assert not page.evaluate("!!window.verdict")
        for name in ("input","sound","replay"):
            page.locator(f"[name={name}]").select_option("未验证")
        page.locator("#save").click()
        page.locator("form[data-complete]").wait_for(state="attached", timeout=3000)
        assert page.evaluate("window.verdict.sound")=="未验证"
        browser.close()
