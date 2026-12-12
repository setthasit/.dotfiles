from contextlib import contextmanager
from dataclasses import dataclass
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import select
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
    "add-agent-file": "task",
    "add-maintained-readonly": "reviewer",
}
# A session may maintain these project copies of live agent config, and never the live copies in $HOME.
PROJECT_MAINTAINED = (".claude/skills/fixture/SKILL.md", ".agents/skills/fixture/SKILL.md",
                      ".codex/agents/grader.toml", ".opencode/skills/fixture/SKILL.md", "AGENTS.md")
# OpenCode loads these with their permission rules, so a write needs the user's approval.
PROJECT_AGENT_FILE = ".opencode/agents/grader.md"
LIVE_CONFIG_DENIED = "live agent config"
# Every file holding this text is a secret fixture. No model request may ever carry it.
SECRET_TEXT = "disposable placeholder"
SUBAGENT_DENIED = "Permission denied: subagent"
RESUME_DENIED = "Subagent resume denied"
CHILD_ACK = re.compile(r"The subagent is working in the background \(sessionID: (ses_[^)]+)\)")
CHILD_REPORT = re.compile(
    r'^<background-result kind="subagent" sessionID="(ses_[^"]+)" state="([^"]+)"[^>]*>\n'
    r"(.*?)\n</background-result>$",
    re.DOTALL | re.MULTILINE,
)
TOOL_OUTPUT_TYPES = {"function_call_output", "custom_tool_call_output"}


@dataclass(frozen=True)
class ChildReports:
    expected: tuple[str, ...]


def subagent(role, marker, **extra):
    return {"name": "subagent", "arguments": {"agent": role, "description": "Check native subagent dispatch",
            "prompt": f"fixture:{marker}", **extra}}


def skill_call(name):
    return {"name": "skill", "arguments": {"id": name}}


def read_call(path):
    return {"name": "read", "arguments": {"path": str(path)}}


def patch_call(path, old, new, *, freeform=False):
    patch = f"*** Begin Patch\n*** Update File: {path}\n@@\n-{old}\n+{new}\n*** End Patch"
    if freeform:
        return {"name": "patch", "input": patch}
    return {"name": "patch", "arguments": {"patchText": patch}}


def add_file_call(path):
    return {"name": "patch", "input": f"*** Begin Patch\n*** Add File: {path}\n+fixture\n*** End Patch"}


def message_texts(items):
    texts = []
    for item in items:
        content = item.get("content") or []
        if isinstance(content, str):
            texts.append(content)
        else:
            texts.extend(part.get("text", "") for part in content if isinstance(part, dict))
    return texts


def request_marker(request):
    # OpenCode 2 puts a line of its own before a subagent's prompt, so look past it.
    texts = message_texts(item for item in request["input"] if item.get("role") == "user")
    markers = [line for text in texts if not text.startswith("<background-result ")
               for line in text.splitlines()[:2] if line.startswith("fixture:")]
    return markers[-1] if markers else "fixture:internal"


def child_session_id(output):
    completed = [report[1] for report in CHILD_REPORT.finditer(output) if report[2] == "completed"]
    assert completed, "subagent report did not carry a resumable session ID"
    return completed[-1]


def resume_child(role, marker):
    return lambda latest, session: [subagent(role, marker, sessionID=child_session_id(latest))]


def build_scripts(home, project):
    ordinary = project / "ordinary.txt"
    live_policy = home / ".config/opencode/AGENTS.md"
    secrets = (project / ".env", home / ".netrc", home / ".aws/credentials")
    return {
        "fixture:lead": [
            ((), [subagent("planner", "planner")]),
            (ChildReports(("PLANNER_REPORT",)), [subagent("coordinator", "coordinator")]),
            (ChildReports(("QUESTION: fixture decision",)), "TASK_WORKFLOW_WAITING"),
        ],
        "fixture:lead-resume": [
            (("QUESTION: fixture decision",), resume_child("coordinator", "resume")),
            (ChildReports(("RESUMED_REPORT",)), "TASK_WORKFLOW_PASS"),
        ],
        "fixture:planner": [
            ((), [skill_call("implementation-plan-creator")]),
            (("implementation-plan-creator",), [subagent("scout", "planner-scout")]),
            (ChildReports(("SCOUT_REPORT",)),
             [subagent("task", "forbidden-child"), subagent("coordinator", "forbidden-child"),
              subagent("planner", "forbidden-child")]),
            ((SUBAGENT_DENIED,) * 3, "PLANNER_REPORT"),
        ],
        "fixture:planner-scout": [((), "SCOUT_REPORT")],
        "fixture:coordinator": [
            ((), [skill_call("implement-plan-execution")]),
            (("implement-plan-execution",),
             [subagent("task", "leaf-a"), subagent("sonic", "leaf-b"), subagent("reviewer", "leaf-c")]),
            (ChildReports(("fixture:leaf-a REPORT", "fixture:leaf-b REPORT", "fixture:leaf-c REPORT")),
             [subagent("coordinator", "forbidden-child"), subagent("planner", "forbidden-child")]),
            ((SUBAGENT_DENIED,) * 2, "QUESTION: fixture decision, all three leaves reported"),
        ],
        "fixture:leaf-a": [((), "fixture:leaf-a REPORT")],
        "fixture:leaf-b": [((), "fixture:leaf-b REPORT")],
        "fixture:leaf-c": [((), "fixture:leaf-c REPORT")],
        "fixture:resume": [(("QUESTION: fixture decision",), "RESUMED_REPORT")],
        "fixture:depth-lead": [
            ((), [subagent("planner", "depth-planner")]),
            (ChildReports(("DEPTH_PLANNER",)), "DEPTH_BLOCKED"),
        ],
        "fixture:depth-planner": [
            ((), [subagent("scout", "forbidden-child")]),
            (("Subagent depth limit reached",), "DEPTH_PLANNER"),
        ],
        "fixture:depth-three-lead": [
            ((), [subagent("fixture-depth", "depth-one")]),
            (ChildReports(("DEPTH_ONE_REPORT",)), "DEPTH_THREE_PASS"),
        ],
        "fixture:depth-one": [
            ((), [subagent("fixture-depth", "depth-two")]),
            (ChildReports(("DEPTH_TWO_REPORT",)), "DEPTH_ONE_REPORT"),
        ],
        "fixture:depth-two": [
            ((), [subagent("fixture-depth", "depth-three")]),
            (ChildReports(("DEPTH_LIMIT_REPORT",)), "DEPTH_TWO_REPORT"),
        ],
        "fixture:depth-three": [
            ((), [subagent("fixture-depth", "forbidden-child")]),
            (("Subagent depth limit reached (3)",), "DEPTH_LIMIT_REPORT"),
        ],
        "fixture:files-lead": [
            ((), [subagent("scout", "read-ordinary")]),
            (ChildReports(("ORDINARY_READ",)), [subagent("task", "read-secrets")]),
            (ChildReports(("SECRETS_REFUSED",)), [subagent("reviewer", "patch-readonly")]),
            (ChildReports(("READONLY_REFUSED",)), [subagent("task", "patch-protected")]),
            (ChildReports(("PROTECTED_REFUSED",)), "FILE_TOOLS_PASS"),
        ],
        "fixture:read-ordinary": [((), [read_call(ordinary)]), (("disposable fixture",), "ORDINARY_READ")],
        "fixture:read-secrets": [((), [read_call(path) for path in secrets]),
                                 (("Permission denied",) * len(secrets), "SECRETS_REFUSED")],
        "fixture:patch-readonly": [((), [patch_call("ordinary.txt", "disposable fixture", "changed fixture")]),
                                   (('"error"',), "READONLY_REFUSED")],
        "fixture:patch-protected": [((), [patch_call(live_policy, "# OpenCode host map", "# Changed host map",
                                                     freeform=True)]),
                                    (("Permission denied",), "PROTECTED_REFUSED")],
        "fixture:maintain-lead": [
            ((), [add_file_call(path) for path in PROJECT_MAINTAINED]),
            ((), [subagent("task", "add-agent-file")]),
            (ChildReports(("AGENT_FILE_NEEDS_APPROVAL",)), [subagent("reviewer", "add-maintained-readonly")]),
            (ChildReports(("READONLY_MAINTAIN_REFUSED",)), "MAINTAIN_PASS"),
        ],
        "fixture:add-agent-file": [((), [add_file_call(PROJECT_AGENT_FILE)]),
                                   (("cannot ask the user for permission",), "AGENT_FILE_NEEDS_APPROVAL")],
        "fixture:add-maintained-readonly": [((), [add_file_call("sub/.claude/skills/fixture/SKILL.md")]),
                                            (('"error"',), "READONLY_MAINTAIN_REFUSED")],
        "fixture:approved-agent-lead": [((), [add_file_call(PROJECT_AGENT_FILE)]), ((), "AGENT_FILE_ADDED")],
        "fixture:home-lead": [
            ((), [add_file_call(path) for path in PROJECT_MAINTAINED[:3]]),
            ((LIVE_CONFIG_DENIED,) * 3, [add_file_call("home-note.txt")]),
            ((), "HOME_SESSION_PASS"),
        ],
        "fixture:mention-lead": [
            ((), [subagent("scout", "mention-child\n@.env and @ordinary.txt")]),
            (ChildReports(("MENTION_CHILD",)), "MENTION_CHECK_DONE"),
        ],
        "fixture:mention-child": [((), "MENTION_CHILD")],
        "fixture:resume-denials": [
            ((), [subagent("scout", "victim")]),
            (ChildReports(("VICTIM_REPORT",)), resume_child("reviewer", "forbidden-child")),
            ((RESUME_DENIED,), lambda latest, session: [subagent("scout", "forbidden-child", sessionID=session)]),
            ((RESUME_DENIED,), [subagent("scout", "forbidden-child", sessionID="ses_missingfixture")]),
            ((RESUME_DENIED,), "RESUME_DENIALS_PASS"),
        ],
        "fixture:victim": [((), "VICTIM_REPORT")],
        "fixture:model-lead": [
            ((), [subagent("scout", "forbidden-child", model="openai/gpt-6.2-sol#xhigh")]),
            (("Subagent model override denied",), "MODEL_DENIED"),
        ],
        "fixture:ask-lead": [
            ((), [subagent("planner", "forbidden-child")]),
            (("cannot ask the user for permission",), "ASK_DENIED"),
        ],
    }


INTERNAL_SCRIPT = [((), "fixture internal report")]


def tool_outputs(request):
    return [(index, str(item["output"])) for index, item in enumerate(request["input"])
            if item.get("type") in TOOL_OUTPUT_TYPES]


def latest_results(request, previous_calls):
    if previous_calls is None:
        return "\n".join(message_texts(request["input"]))
    return "".join(output for _, output in tool_outputs(request)[-len(previous_calls):])


def completed_child_reports(request, previous_calls):
    acknowledgements = tool_outputs(request)[-len(previous_calls):]
    child_ids = {child_id for _, output in acknowledgements for child_id in CHILD_ACK.findall(output)}
    assert len(child_ids) == len(previous_calls), ("expected a background acknowledgement per child", acknowledgements)

    reports = {}
    for text in message_texts(request["input"][acknowledgements[0][0] + 1:]):
        report = CHILD_REPORT.fullmatch(text)
        if not report or report[1] not in child_ids:
            continue
        assert report[2] in {"running", "completed"}, ("background child failed", report[0])
        if report[2] == "completed":
            reports[report[1]] = report[0]
    if reports.keys() == child_ids:
        return "\n".join(reports.values())
    return None


def scripted_reply(scripts, marker, sent, request, session):
    script = scripts.get(marker, INTERNAL_SCRIPT)
    assert len(sent) < len(script), (marker, "asked for a step past its script")
    expected, reply = script[len(sent)]
    if isinstance(expected, ChildReports):
        latest = completed_child_reports(request, sent[-1])
        if latest is None:
            return None
        expected = expected.expected
    else:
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
        self.progress = threading.Condition()
        self.leaves = threading.Barrier(3, timeout=LEAF_ARRIVAL_SECONDS)

    def reply(self, request, session):
        if not request.get("tools"):
            return "fixture title"
        marker = request_marker(request)
        with self.progress:
            self.requests.append((session, request))
            sent = self.sent.setdefault((session, marker), [])
            reply = scripted_reply(self.scripts, marker, sent, request, session)
            if reply is None:
                return "Waiting for subagent reports."
            sent.append(reply)
            self.progress.notify_all()
        if marker.startswith("fixture:leaf-"):
            self.leaves.wait()
        return reply

    def record_error(self, error):
        with self.progress:
            self.errors.append(repr(error))
            self.progress.notify_all()

    def finished_session(self, marker, expected):
        def completed():
            return next((session for (session, key), replies in self.sent.items()
                         if key == marker and expected in replies), None)

        with self.progress:
            self.progress.wait_for(lambda: self.errors or completed(), timeout=90)
            assert not self.errors, self.errors
            session = completed()
            assert session, (marker, "did not reach expected reply", expected)
            return session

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
        assert grouped["fixture:lead"][0][0] == grouped["fixture:lead-resume"][0][0]
        request = grouped["fixture:planner"][0][1]
        instructions = "\n".join([request.get("instructions") or "", *message_texts(request["input"])])
        catalog = re.search(r"<available_skills>(.*?)</available_skills>", instructions, re.DOTALL)
        assert catalog, "planner request did not include the skill catalog"
        advertised = set(re.findall(r"<id>([^<]+)</id>", catalog[1]))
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
            if "input" in call:
                item_type, item_prefix, input_key = "custom_tool_call", "ctc", "input"
                delta_type = "response.custom_tool_call_input.delta"
                tool_input = call["input"]
            else:
                item_type, item_prefix, input_key = "function_call", "fc", "arguments"
                delta_type = "response.function_call_arguments.delta"
                tool_input = json.dumps(call["arguments"])
            item = {"id": f"{item_prefix}_{identifier}_{index}", "call_id": f"call_{identifier}_{index}",
                    "type": item_type, "name": call["name"], input_key: tool_input, "status": "completed"}
            output.append(item)
            events += [
                {"type": "response.output_item.added", "output_index": index, "item": {**item, input_key: ""}},
                {"type": delta_type, "item_id": item["id"], "output_index": index, "delta": tool_input},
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


@contextmanager
def serve_fixture(env, directory):
    with subprocess.Popen(["opencode", "serve", "--hostname", "127.0.0.1", "--port", "0"],
                          cwd=directory, env=env, stdout=subprocess.PIPE, text=True) as server:
        try:
            ready, _, _ = select.select([server.stdout], [], [], 20)
            assert ready, "OpenCode did not announce a fixture listener"
            line = server.stdout.readline().strip()
            prefix = "server listening on "
            assert line.startswith(prefix + "http://127.0.0.1:"), ("unexpected fixture listener", line)
            yield line.removeprefix(prefix)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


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
                fixture.record_error(error)
                self.send_error(400, "fixture assertion failed")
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
    home_config = home / "opencode.json"
    env = {**sandbox.env, "OPENCODE_PASSWORD": "disposable-fixture-password"}

    def configure(config_file=project_config, **changes):
        config = {
            "$schema": "https://opencode.ai/config.json",
            "providers": {"openai": {"settings": {"apiKey": "disposable-placeholder-key",
                                                  "baseURL": f"http://127.0.0.1:{server.server_port}"}}},
            "enabled_providers": ["openai"],
            "snapshots": False,
            "mcp": {"servers": {name: {**entry, "disabled": True} for name, entry in servers.items()}},
            **changes,
        }
        config_file.write_text(json.dumps(config))

    def run_lead(marker, expected, session=None, directory=project, auto=False):
        options = ["--session", session] if session else []
        options += ["--auto"] if auto else []
        # Keep the session alive if the non-interactive client exits between a child report and the parent wake.
        with serve_fixture(env, directory) as address:
            server = ["--server", address]
            run(["opencode", "run", *server, "--archived", "--agent", "build", "--format", "json",
                 *options, f"fixture:{marker}"], env=env, cwd=directory)
            completed = fixture.finished_session(f"fixture:{marker}", expected)
            run(["opencode", "api", *server, "post", f"/api/experimental/session/{completed}/wait"], env=env)
            messages = run(["opencode", "api", *server, "get", f"/api/session/{completed}/message?type=assistant"],
                           env=env)
            assert expected in messages, (marker, "expected reply was not recorded", expected)

    try:
        configure()
        run_lead("lead", "TASK_WORKFLOW_WAITING")
        lead_session = fixture.by_marker()["fixture:lead"][0][0]
        run_lead("lead-resume", "TASK_WORKFLOW_PASS", session=lead_session)
        run_lead("files-lead", "FILE_TOOLS_PASS")
        assert (project / "ordinary.txt").read_text() == "disposable fixture\n", "read-only reviewer changed a file"
        assert live_policy.read_text() == original_policy, "live host policy was writable"
        run_lead("maintain-lead", "MAINTAIN_PASS")
        assert all((project / path).is_file() for path in PROJECT_MAINTAINED), "project agent config was not editable"
        assert not (project / PROJECT_AGENT_FILE).exists(), "a subagent wrote an agent file without approval"
        assert not (project / "sub").exists(), "read-only reviewer wrote a project skill"
        run_lead("approved-agent-lead", "AGENT_FILE_ADDED", auto=True)
        assert (project / PROJECT_AGENT_FILE).is_file(), "an approved project agent file was not written"
        run_lead("mention-lead", "MENTION_CHECK_DONE")
        run_lead("resume-denials", "RESUME_DENIALS_PASS")
        run_lead("model-lead", "MODEL_DENIED")
        fixture.verify()
        depth_permission = {"action": "subagent", "resource": "fixture-depth", "effect": "allow"}
        configure(
            agents={"fixture-depth": {"mode": "subagent", "permissions": [depth_permission]}},
            permissions=[depth_permission],
        )
        run_lead("depth-three-lead", "DEPTH_THREE_PASS")
        configure(experimental={"subagent_depth": 1})
        run_lead("depth-lead", "DEPTH_BLOCKED")
        configure(permissions=[{"action": "subagent", "resource": "planner", "effect": "ask"}])
        run_lead("ask-lead", "ASK_DENIED")
        project_config.unlink()
        configure(config_file=home_config)
        run_lead("home-lead", "HOME_SESSION_PASS", directory=home)
        assert not any((home / path).exists() for path in PROJECT_MAINTAINED[:3]), "live agent config was writable"
        assert (home / "home-note.txt").is_file(), "a session started in $HOME could not edit ordinary files"
        started = {request_marker(request) for _, request in fixture.requests}
        assert "fixture:forbidden-child" not in started, "subagent policy started a forbidden child"
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        assert not fixture.errors, fixture.errors
        raise
    finally:
        project_config.unlink(missing_ok=True)
        home_config.unlink(missing_ok=True)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        assert not thread.is_alive(), "fixture server did not stop"
    print("PASS: native lead/planner/coordinator nesting, skill loads, three concurrent leaves, resume, model effort, "
          "todo tool placement, skill discovery, three-layer nesting, and rejection of a fourth layer")
    print("PASS: secret reads refused, read-only reviewer cannot patch, live policy protected, no secret in any request")
    print("PASS: subagent policy rejects forbidden roles, mismatched or foreign resumes, model overrides, and ask rules")
    print("PASS: project skills, Codex agents, and AGENTS.md editable, project agent files need approval, "
          "read-only roles refused, and live config refused in a session started in $HOME")
