"""真实 pi 进程配合离线 SSE，不读取用户凭据或访问模型。"""
import json
import os
from pathlib import Path

import pytest

from pi_factory import game, studio_config, studio_runs, worker


@pytest.fixture
def offline_stream(tmp_path, monkeypatch):
    provider = tmp_path / "stream-fixture.mjs"
    provider.write_text(r"""
import {appendFileSync} from 'node:fs'
export default function(pi){
  const log = data => appendFileSync(process.env.LOG, JSON.stringify({...data, at:Date.now()})+'\n')
  pi.registerTool({name:'offline_slow',label:'offline',description:'offline',
    parameters:{type:'object',properties:{}},
    async execute(){
      log({tool:'start'})
      await new Promise(resolve=>setTimeout(resolve,350))
      log({tool:'end'})
      return {content:[{type:'text',text:'fixture-result'}],details:{}}
    }})
  const outcomes = JSON.parse(process.env.OUTCOMES)
  let trial, sample = 0
  pi.registerTool({name:'project_playtest',label:'trial',description:'trial',
    parameters:{type:'object',properties:{}},
    async execute(){
      if (trial === 'trial-ok') return {content:[{type:'text',text:'passed'}],details:{}}
      const id = trial === 'trial-other' ? 1 : 2
      throw Error('自测未通过：qa-'+id+'-390x844-touch 第 2 步 控件未出现。目标元素采样：'+(++sample)+'ms 无布局框')
    }})
  const encoder = new TextEncoder()
  globalThis.fetch = async (url, init) => {
    const payload = JSON.parse(init.body)
    const kind = payload.model === 'backup' ? 'ok' : outcomes.shift()
    log({kind, model:payload.model, stream:payload.stream,hasTool:init.body.includes('fixture-result'),
      focused:init.body.includes('自测已连续失败两次')})
    if (kind === 'auth') return Response.json({error:{message:'unauthorized'}},{status:401})
    if (kind === 'headers') return new Promise((resolve,reject)=>{
      init.signal.addEventListener('abort',()=>{log({aborted:kind});reject(init.signal.reason)})
    })
    let interval
    return new Response(new ReadableStream({
      start(controller){
        function write(text){controller.enqueue(encoder.encode(text))}
        function delta(data,finish=null){
          write('data: '+JSON.stringify({choices:[{index:0,delta:data,finish_reason:finish}]})+'\n\n')
        }
        if (kind === 'tool' || kind?.startsWith('trial')){
          trial = kind
          delta({role:'assistant',tool_calls:[{index:0,id:'t1',type:'function',
            function:{name:kind==='tool'?'offline_slow':'project_playtest',arguments:'{}'}}]},'tool_calls')
          write('data: [DONE]\n\n')
          controller.close()
          return
        }
        if (kind === 'ok'){
          delta({role:'assistant',content:'done'},'stop')
          write('data: [DONE]\n\n')
          controller.close()
          return
        }
        if (kind === 'partial') delta({role:'assistant',content:'discard'})
        if (kind === 'slow' || kind === 'reasoning'){
          let n = 0
          interval = setInterval(()=>{
            if (++n < 5) delta(kind === 'slow' ? {role:'assistant',content:'x'} : {reasoning_content:'x'})
            else {
              clearInterval(interval)
              delta({content:'y'},'stop')
              write('data: [DONE]\n\n')
              controller.close()
            }
          },60)
        } else {
          interval=setInterval(()=>write(': keepalive\n\ndata: {"choices":[]}\n\ndata: {"type":"response.in_progress"}\n\n'),20)
        }
        init.signal.addEventListener('abort',()=>{clearInterval(interval);log({aborted:kind})})
      },
      cancel(){clearInterval(interval)}
    }),{headers:{'Content-Type':'text/event-stream'}})
  }
}
""")
    cfg = studio_config.load().model_copy(update={
        "max_seconds": 80, "model": "fixture/primary", "fallbacks": [
            studio_config.ModelChoice.model_construct(model="fixture/backup", thinking="high")
        ],
    })
    monkeypatch.setattr(game.models, "request_env", lambda _: {})
    monkeypatch.setattr(studio_config, "load", lambda: cfg)
    if os.getenv("CHUANGYOU_REAL_TIMER") != "1":
        monkeypatch.setattr(game, "STREAM_IDLE_SECONDS", .18)
    log = tmp_path / "stream.jsonl"
    real = game.rpc_turn
    outcomes = []

    def invoke(argv, cwd, env, *args, **kwargs):
        if "trial" in outcomes:
            index = argv.index("--no-tools")
            argv[index:index+1] = ["--tools", "project_playtest"]
            kwargs["on_tool"] = worker.Worker().checkpoint
        if "tool" in outcomes:
            index = argv.index("--no-tools")
            argv[index:index+1] = ["--tools","offline_slow"]
        env.update(HOME=str(cwd), LOG=str(log), OUTCOMES=json.dumps(outcomes))
        (Path(cwd)/"models.json").write_text(json.dumps({"providers":{"fixture":{
            "baseUrl":"https://fixture.invalid/v1", "api":"openai-completions", "apiKey":"offline",
            "models":[{"id":name,"name":name,"contextWindow":64000,"maxTokens":4096}
                      for name in ("primary","backup")],
        }}}))
        return real([*argv,"-e",str(provider)],cwd,env,*args,**kwargs)

    monkeypatch.setattr(game, "rpc_turn", invoke)
    studio_runs.initialize(tmp_path)
    with studio_runs.scope(tmp_path, "offline", "offline", "答疑"):
        yield outcomes, lambda: [json.loads(line) for line in log.read_text().splitlines()]


def test_idle_header_heartbeat_partial_retry_and_switch(offline_stream):
    outcomes, records = offline_stream
    outcomes.extend(["headers","heartbeat","partial"])
    attempt = {}
    assert game.ask_pi("offline", attempt) == "done"
    log = records()
    assert [row.get("kind") or row["aborted"] for row in log] == [
        "headers","headers","heartbeat","heartbeat","partial","partial","ok"]
    assert [row["model"] for row in log if "model" in row] == ["primary"]*3 + ["backup"]
    for start in (2,4):
        assert 1950 <= log[start]["at"] - log[start-1]["at"] < 3500
    for start in (0,2,4):
        assert game.STREAM_IDLE_SECONDS*1000-20 <= log[start+1]["at"] - log[start]["at"] < game.STREAM_IDLE_SECONDS*1000+1500
    assert "分片" in attempt["switches"][0]["reason"]
    run = studio_runs.current.get()
    assert any("重试 2/2" in row for row in run.job["history"])
    assert run.feed.raw == "done"


@pytest.mark.parametrize("kind, expected", [("slow", "xxxxy"), ("reasoning", "y")])
def test_live_chunks_are_not_a_total_timeout(offline_stream, kind, expected):
    outcomes, records = offline_stream
    outcomes.append(kind)
    assert game.ask_pi("offline",{}) == expected
    assert len(records()) == 1


def test_real_pi_tool_errors_trigger_focused_repair(offline_stream):
    outcomes, records = offline_stream
    outcomes.extend(["trial"] * 3 + ["ok"])
    with pytest.raises(worker.RepeatedTrial) as exc:
        game.ask_pi("offline", {})
    assert exc.value.case == "qa-2"
    assert len(records()) == 3
    assert records()[-1]["focused"]


def test_changed_or_successful_trial_resets_failure_count(offline_stream):
    outcomes, records = offline_stream
    outcomes.extend(["trial", "trial", "trial-other", "trial", "trial", "trial-ok", "trial", "ok"])
    assert game.ask_pi("offline", {}) == "done"
    assert len(records()) == 8


def test_no_retry_on_auth(offline_stream):
    outcomes, records = offline_stream
    outcomes.append("auth")
    with pytest.raises(ValueError, match="身份验证失败"):
        game.ask_pi("offline",{})
    assert len(records()) == 1


def test_idle_exhausted_with_no_backup(offline_stream, monkeypatch):
    studio_config.load().fallbacks = []
    monkeypatch.setattr(game, "RETRY_DELAY_MS", 50)
    outcomes, records = offline_stream
    outcomes.extend(["partial"] * 3)
    with pytest.raises(ValueError, match="分片"):
        game.ask_pi("offline", {})
    assert [r["model"] for r in records() if "model" in r] == ["primary"] * 3


def test_timeout_keeps_completed_tool_without_replaying_it(offline_stream, monkeypatch):
    monkeypatch.setattr(game, "RETRY_DELAY_MS", 50)
    outcomes, records = offline_stream
    outcomes.extend(["tool","partial","ok"])
    assert game.ask_pi("offline", {}) == "done"
    log = records()
    assert [r.get("tool") for r in log if "tool" in r] == ["start", "end"]
    assert [r["hasTool"] for r in log if "kind" in r] == [False, True, True]


@pytest.mark.parametrize("model", ["deepseek/deepseek-flash", "openrouter/deepseek/deepseek-v4.1-flash",
                                    "openai/gpt-5.4"])
def test_builtin_routes_use_the_same_watchdog(offline_stream, monkeypatch, model):
    cfg = studio_config.load()
    cfg.model = model
    monkeypatch.setattr(game, "RETRY_DELAY_MS", 50)
    monkeypatch.setattr(game.models, "request_env", lambda m: {
        "OPENROUTER_API_KEY":"offline","OPENAI_API_KEY":"offline","DEEPSEEK_API_KEY":"offline"})
    outcomes, records = offline_stream
    outcomes.extend(["heartbeat"] * 3)
    attempt = {}
    assert game.ask_pi("offline", attempt) == "done"
    assert "分片" in attempt["switches"][0]["reason"]
    assert [r["model"] for r in records() if "model" in r] == [model.split("/",1)[1]]*3+["backup"]


def test_abort_during_retry(offline_stream):
    outcomes, records = offline_stream
    outcomes.extend(["partial","ok"])
    run = studio_runs.current.get()
    token = game.cancel_requested.set(lambda: any("模型分片超时" in s for s in run.job["history"]))
    try:
        with pytest.raises(ValueError):
            game.ask_pi("offline",{})
    finally:
        game.cancel_requested.reset(token)
    assert len(records()) == 2
    assert run.feed.raw == ""
