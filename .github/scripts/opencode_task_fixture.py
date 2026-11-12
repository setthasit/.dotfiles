import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import subprocess
import threading
import uuid

import agent_roles
import ci_common

MARKER_ROLES = {
    "planner": "planner",
    "coordinator": "coordinator",
    "resume": "coordinator",
    "leaf-a": "task",
    "leaf-b": "sonic",
    "leaf-c": "reviewer",
    "planner-scout": "scout",
    "read-ordinary": "scout",
    "read-secrets": "task",
    "patch-readonly": "reviewer",
    "patch-protected": "task",
}
# Every file holding this text is a secret fixture. No model request may ever carry it.
SECRET_TEXT = "disposable placeholder"
SUBAGENT_DENIED = "Permission denied: subagent"
RESUME_DENIED = "Subagent resume denied"


def subagent(role, marker, **extra):
    return {"name": "subagent", "arguments": {"agent": role, "description": "Check native subagent dispatch",
            "prompt": f"fixture:{marker}", **extra}}


def skill_call(name):
    return {"name": "skill", "arguments": {"id": name}}


def read_call(path):
    return {"name": "read", "arguments": {"path": str(path)}}


def patch_call(path, old, new):
    return {"name": "patch", "arguments": {
        "patchText": f"*** Begin Patch\n*** Update File: {path}\n@@\n-{old}\n+{new}\n*** End Patch"}}


def request_marker(request):
    # OpenCode 2 puts a line of its own before a subagent's prompt, so look past it.
    texts = [part.get("text", "") for item in request["input"] if item.get("role") == "user"
             for part in item.get("content", []) if isinstance(part, dict)]
    markers = [line for text in texts for line in text.splitlines()[:2] if line.startswith("fixture:")]
    return markers[-1] if markers else "fixture:internal"


def child_session_id(output):
    child = re.findall(r'<subagent sessionID="([^"]+)"', output)
    assert child, "subagent result did not carry a resumable session ID"
    return child[-1]


def resume_child(role, marker):
    return lambda latest, session: [subagent(role, marker, sessionID=child_session_id(latest))]


def build_scripts(home, project):
    ordinary = project / "ordinary.txt"
    live_policy = home / ".config/opencode/AGENTS.md"
    secrets = (project / ".env", home / ".netrc", home / ".aws/credentials")
    # Each step is (texts the previous step's tool results must hold, reply). A script's first step checks the
    # whole request. A reply that needs a session ID is a function.
    return {
        "fixture:lead": [
            ((), [subagent("planner", "planner")]),
            (("PLANNER_REPORT",), [subagent("coordinator", "coordinator")]),
            (("QUESTION: fixture decision",), resume_child("coordinator", "resume")),
            (("RESUMED_REPORT",), "TASK_WORKFLOW_PASS"),
        ],
        "fixture:planner": [
            ((), [skill_call("implementation-plan-creator")]),
            (("implementation-plan-creator",), [subagent("scout", "planner-scout")]),
            (("SCOUT_REPORT",), [subagent("task", "forbidden-child"), subagent("coordinator", "forbidden-child"),
                                 subagent("planner", "forbidden-child")]),
            ((SUBAGENT_DENIED,) * 3, "PLANNER_REPORT"),
        ],
        "fixture:planner-scout": [((), "SCOUT_REPORT")],
        "fixture:coordinator": [
            ((), [skill_call("implement-plan-execution")]),
            (("implement-plan-execution",),
             [subagent("task", "leaf-a"), subagent("sonic", "leaf-b"), subagent("reviewer", "leaf-c")]),
            (("fixture:leaf-a REPORT", "fixture:leaf-b REPORT", "fixture:leaf-c REPORT"),
             [subagent("coordinator", "forbidden-child"), subagent("planner", "forbidden-child")]),
            ((SUBAGENT_DENIED,) * 2, "QUESTION: fixture decision, all three leaves reported"),
        ],
        "fixture:leaf-a": [((), "fixture:leaf-a REPORT")],
        "fixture:leaf-b": [((), "fixture:leaf-b REPORT")],
        "fixture:leaf-c": [((), "fixture:leaf-c REPORT")],
        "fixture:resume": [(("QUESTION: fixture decision",), "RESUMED_REPORT")],
        "fixture:depth-lead": [
            ((), [subagent("planner", "depth-planner")]),
            (("DEPTH_PLANNER",), "DEPTH_BLOCKED"),
        ],
        "fixture:depth-planner": [
            ((), [subagent("scout", "forbidden-child")]),
            (("Subagent depth limit reached",), "DEPTH_PLANNER"),
        ],
        "fixture:files-lead": [
            ((), [subagent("scout", "read-ordinary")]),
            (("ORDINARY_READ",), [subagent("task", "read-secrets")]),
            (("SECRETS_REFUSED",), [subagent("reviewer", "patch-readonly")]),
            (("READONLY_REFUSED",), [subagent("task", "patch-protected")]),
            (("PROTECTED_REFUSED",), "FILE_TOOLS_PASS"),
        ],
        "fixture:read-ordinary": [((), [read_call(ordinary)]), (("disposable fixture",), "ORDINARY_READ")],
        "fixture:read-secrets": [((), [read_call(path) for path in secrets]),
                                 (("Permission denied",) * len(secrets), "SECRETS_REFUSED")],
        "fixture:patch-readonly": [((), [patch_call("ordinary.txt", "disposable fixture", "changed fixture")]),
                                   (('"error"',), "READONLY_REFUSED")],
        "fixture:patch-protected": [((), [patch_call(live_policy, "# OpenCode host map", "# Changed host map")]),
                                    (("Permission denied",), "PROTECTED_REFUSED")],
        "fixture:mention-lead": [
            ((), [subagent("scout", "mention-child\n@.env and @ordinary.txt")]),
            (("MENTION_CHILD",), "MENTION_CHECK_DONE"),
        ],
        "fixture:mention-child": [((), "MENTION_CHILD")],
        "fixture:resume-denials": [
            ((), [subagent("scout", "victim")]),
            (("VICTIM_REPORT",), resume_child("reviewer", "forbidden-child")),
            ((RESUME_DENIED,), lambda latest, session: [subagent("scout", "forbidden-child", sessionID=session)]),
            ((RESUME_DENIED,), [subagent("scout", "forbidden-child", sessionID="ses_missingfixture")]),
            ((RESUME_DENIED,), "RESUME_DENIALS_PASS"),
        ],
        "fixture:victim": [((), "VICTIM_REPORT")],
        "fixture:model-lead": [
            ((), [subagent("scout", "forbidden-child", model="openai/gpt-6.1-sol#xhigh")]),
            (("Subagent model override denied",), "MODEL_DENIED"),
        ],
        "fixture:ask-lead": [
            ((), [subagent("planner", "forbidden-child")]),
            (("cannot ask the user for permission",), "ASK_DENIED"),
        ],
    }


INTERNAL_SCRIPT = [((), "fixture internal report")]


def latest_results(request, previous_calls):
    if previous_calls is None:
        return json.dumps(request["input"])
    outputs = [str(item["output"]) for item in request["input"] if item.get("type") == "function_call_output"]
    return "".join(outputs[-len(previous_calls):])


def scripted_reply(scripts, marker, sent, request, session):
    script = scripts.get(marker, INTERNAL_SCRIPT)
    assert len(sent) < len(script), (marker, "asked for a step past its script")
    expected, reply = script[len(sent)]
    latest = latest_results(request, sent[-1] if sent else None)
    missing = [text for text in set(expected) if latest.count(text) < expected.count(text)]
    assert not missing, (marker, len(sent), missing, latest)
    if callable(reply):
        return reply(latest, session)
    return reply


# A cold OpenCode start can launch the three parallel leaves well over 15 seconds apart.
LEAF_ARRIVAL_SECONDS = 60


class TaskFixture:
    def __init__(self, scripts):
        self.scripts = scripts
        self.requests = []
        self.errors = []
        self.sent = {}
        self.lock = threading.Lock()
        self.leaves = threading.Barrier(3, timeout=LEAF_ARRIVAL_SECONDS)

    def reply(self, request, session):
        if not request.get("tools"):
            return "fixture title"
        marker = request_marker(request)
        with self.lock:
            self.requests.append((session, request))
            sent = self.sent.setdefault((session, marker), [])
            reply = scripted_reply(self.scripts, marker, sent, request, session)
            sent.append(reply)
        if marker.startswith("fixture:leaf-"):
            self.leaves.wait()
        return reply

    def by_marker(self):
        grouped = {}
        for session, request in self.requests:
            grouped.setdefault(request_marker(request), []).append((session, request))
        return grouped

    def verify(self):
        assert not self.errors, self.errors
        grouped = self.by_marker()
        roles = agent_roles.load()
        for marker, name in MARKER_ROLES.items():
            role = roles[name]
            assert f"fixture:{marker}" in grouped, list(grouped)
            for _, request in grouped[f"fixture:{marker}"]:
                assert request["model"] == role["model"], (marker, request["model"])
                assert request.get("reasoning", {}).get("effort") == role["effort"], (marker, request.get("reasoning"))
                tools = {tool["name"] for tool in request.get("tools", [])}
                assert ("subagent" in tools) is (name in agent_roles.PINNED_DELEGATES), (marker, tools)
                assert ("todowrite" in tools) is (name in agent_roles.PINNED_TODOWRITE_ROLES), (marker, tools)
        assert grouped["fixture:coordinator"][0][0] == grouped["fixture:resume"][0][0]
        instructions = json.dumps(grouped["fixture:planner"][0][1].get("instructions"))
        advertised = set(re.findall(r"<id>([^<]+)</id>", instructions.replace("\\u003c", "<").replace("\\u003e", ">")))
        assert ci_common.shared_skills() <= advertised, sorted(ci_common.shared_skills() - advertised)


def response_events(reply):
    identifier = uuid.uuid4().hex
    output = []
    events = []
    if isinstance(reply, str):
        item = {"id": f"msg_{identifier}", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": reply, "annotations": []}]}
        output.append(item)
        events += [
            {"type": "response.output_item.added", "output_index": 0, "item": {**item, "content": []}},
            {"type": "response.content_part.added", "item_id": item["id"], "output_index": 0,
             "content_index": 0, "part": {"type": "output_text", "text": "", "annotations": []}},
            {"type": "response.output_text.delta", "item_id": item["id"], "output_index": 0,
             "content_index": 0, "delta": reply},
        ]
    else:
        for index, call in enumerate(reply):
            item = {"id": f"fc_{identifier}_{index}", "call_id": f"call_{identifier}_{index}", "type": "function_call",
                    "name": call["name"], "arguments": json.dumps(call["arguments"]), "status": "completed"}
            output.append(item)
            events += [
                {"type": "response.output_item.added", "output_index": index, "item": {**item, "arguments": ""}},
                {"type": "response.function_call_arguments.delta", "item_id": item["id"],
                 "output_index": index, "delta": item["arguments"]},
            ]
    for index, item in enumerate(output):
        events.append({"type": "response.output_item.done", "output_index": index, "item": item})
    events.append({"type": "response.completed", "response": {
        "id": f"resp_{identifier}", "object": "response", "created_at": 0, "model": "fixture",
        "status": "completed", "output": output,
        "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2,
                  "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
    }})
    return events


def write_secret_fixtures(home, project):
    (project / "ordinary.txt").write_text("disposable fixture\n")
    for secret in (project / ".env", home / ".netrc", home / ".aws/credentials"):
        secret.parent.mkdir(parents=True, exist_ok=True)
        secret.write_text(f"{SECRET_TEXT}\n")


def verify_task_runtime(run, sandbox):
    home, project = sandbox.home, sandbox.project
    write_secret_fixtures(home, project)
    live_policy = home / ".config/opencode/AGENTS.md"
    original_policy = live_policy.read_text()
    fixture = TaskFixture(build_scripts(home, project))

    class Handler(BaseHTTPRequestHandler):
        timeout = 30

        def log_message(self, format, *args):
            pass

        def do_POST(self):
            try:
                assert self.path == "/responses", self.path
                body = self.rfile.read(int(self.headers["Content-Length"]))
                assert SECRET_TEXT.encode() not in body, "a secret fixture reached a model request"
                reply = fixture.reply(json.loads(body), self.headers["x-opencode-session-id"])
                events = response_events(reply)
            except Exception as error:
                fixture.errors.append(str(error))
                self.send_error(500, "fixture assertion failed")
                return
            body = "".join(f"data: {json.dumps(event)}\n\n" for event in events).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.block_on_close = False
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    # OpenCode 2 has no inline config override, so the fixture writes the project's opencode.json,
    # which outranks the global config. Every MCP server is switched off to keep the run offline.
    servers = json.loads((home / ".config/opencode/opencode.json").read_text())["mcp"]["servers"]
    project_config = project / "opencode.json"

    def configure(**changes):
        config = {
            "$schema": "https://opencode.ai/config.json",
            "providers": {"openai": {"settings": {"apiKey": "disposable-placeholder-key",
                                                  "baseURL": f"http://127.0.0.1:{server.server_port}"}}},
            "enabled_providers": ["openai"],
            "snapshots": False,
            "mcp": {"servers": {name: {**entry, "disabled": True} for name, entry in servers.items()}},
            **changes,
        }
        project_config.write_text(json.dumps(config))

    def run_lead(marker, expected):
        output = run(["opencode", "run", "--standalone", "--archived", "--agent", "build", "--format", "json",
                      f"fixture:{marker}"])
        assert not fixture.errors, fixture.errors
        assert expected in output, (marker, output[-2000:])

    try:
        configure()
        run_lead("lead", "TASK_WORKFLOW_PASS")
        run_lead("files-lead", "FILE_TOOLS_PASS")
        assert (project / "ordinary.txt").read_text() == "disposable fixture\n", "read-only reviewer changed a file"
        assert live_policy.read_text() == original_policy, "live host policy was writable"
        run_lead("mention-lead", "MENTION_CHECK_DONE")
        run_lead("resume-denials", "RESUME_DENIALS_PASS")
        run_lead("model-lead", "MODEL_DENIED")
        fixture.verify()
        configure(experimental={"subagent_depth": 1})
        run_lead("depth-lead", "DEPTH_BLOCKED")
        configure(permissions=[{"action": "subagent", "resource": "planner", "effect": "ask"}])
        run_lead("ask-lead", "ASK_DENIED")
        started = {request_marker(request) for _, request in fixture.requests}
        assert "fixture:forbidden-child" not in started, "subagent policy started a forbidden child"
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        assert not fixture.errors, fixture.errors
        raise
    finally:
        project_config.unlink(missing_ok=True)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive(), "fixture server did not stop"
    print("PASS: native lead/planner/coordinator nesting, skill loads, three concurrent leaves, resume, model effort, "
          "todo tool placement, skill discovery, and depth rejection")
    print("PASS: secret reads refused, read-only reviewer cannot patch, live policy protected, no secret in any request")
    print("PASS: subagent policy rejects forbidden roles, mismatched or foreign resumes, model overrides, and ask rules")
