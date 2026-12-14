#!/usr/bin/env python3
import functools
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib

import agent_roles
import ci_common
from command_tiers import CASES
import secret_paths
from opencode_task_fixture import PROJECT_AGENT_FILE, PROJECT_MAINTAINED, verify_task_runtime

ROLES = agent_roles.load()
PRESETS = (("default", "build"), ("smol", "smol"), ("slow", "slow"), ("plan", "plan"), ("advisor", "advisor"))
GUARD_PLUGINS = (Path(".config/opencode/plugins/subagent-guard/index.js"),
                 Path(".config/opencode/plugins/home-config-guard/index.js"))
READ_ONLY_PRESETS = {"plan", "advisor"}
# Claude Code's session tiers: default and Hard on opus, Light on sonnet, advisor and planning on fable.
CLAUDE_PRESETS = {"default": ("opus", "high"), "smol": ("sonnet", "medium"), "slow": ("opus", "xhigh"),
                  "plan": ("fable", "xhigh"), "advisor": ("fable", "xhigh")}
MAINTENANCE_AGENTS = {"build", "smol", "slow"} | {name for name, permissions in agent_roles.PINNED_PERMISSIONS.items()
                                                  if permissions != "project-read"}
AGENT_FILE_RULES = {f"{prefix}{root}/{directory}/*" for prefix in ("", "*/") for root in (".opencode", ".claude", ".agents")
                    for directory in ("agent", "agents", "mode", "modes")}
PROJECT_AGENT_FILES = (PROJECT_AGENT_FILE, ".claude/agents/grader.md", ".agents/agents/grader.md", "sub/.opencode/agent/x.md")
PROJECT_MAINTAINED_ANYWHERE = (*PROJECT_MAINTAINED, "sub/.claude/skills/fixture/SKILL.md", "../.agents/skills/x/SKILL.md",
                               "/work/other/.codex/agents/grader.toml")
PROJECT_CONFIG_DENIED = ("opencode.json", "sub/opencode.jsonc", ".opencode/opencode.json", ".opencode/plugins/x.js",
                         ".claude/opencode.json", ".claude/settings.json", ".claude/hooks/x.sh", ".agents/hooks/x.sh")


def run_command(command, env, cwd):
    # Spool stdout to a file: OpenCode's JSON output can outgrow a pipe buffer.
    with tempfile.TemporaryFile(mode="w+", dir=env["TMPDIR"]) as output:
        result = subprocess.run(command, env=env, cwd=cwd, text=True, stdout=output,
                                stderr=subprocess.PIPE, timeout=150)
        if result.returncode:
            raise subprocess.CalledProcessError(result.returncode, command, stderr=result.stderr)
        output.seek(0)
        return output.read()


def matches(value, pattern):
    # OpenCode 2 wildcards: `*` is any run of characters including `/`, `?` is one character.
    expression = "".join(".*" if char == "*" else "." if char == "?" else re.escape(char) for char in pattern)
    return re.fullmatch(expression, value, re.DOTALL) is not None


def decision(rules, action, resource):
    # The last matching rule wins. With no match, OpenCode asks.
    effect = "ask"
    for rule in rules:
        resource_matches = matches(resource, rule["resource"])
        if action == "shell" and rule["resource"].endswith(" *"):
            resource_matches = resource_matches or resource == rule["resource"][:-2]
        if matches(action, rule["action"]) and resource_matches:
            effect = rule["effect"]
    return effect


def model_ref(model, effort):
    return {"id": model, "providerID": "claude-agent", "variant": effort}


def verify_agents(home, agents):
    policy = (home / ".config/ai/AGENTS.md").read_text()
    config_dir = home / ".config/opencode"
    assert (config_dir / "AGENTS.md").read_text().startswith(policy)
    rendered_roles = {path.stem for path in (config_dir / "agents").glob("*.md")}
    assert rendered_roles == set(ROLES), ("OpenCode", "missing or extra roles", sorted(rendered_roles ^ set(ROLES)))
    assert not {"general", "explore"} & set(agents), "built-in general or explore agent is still enabled"
    for name in ROLES:
        agent = agents[name]
        codex = tomllib.loads((home / ".codex/agents" / f"{name}.toml").read_text())
        assert agent["mode"] == "subagent", (name, agent["mode"])
        claude = agent_roles.frontmatter(home / ".claude/agents" / f"{name}.md")
        assert agent["model"] == model_ref(claude["model"], claude["effort"]), (name, agent["model"])
        assert agent["system"].strip() == codex["developer_instructions"]
        rules = agent["permissions"]
        assert decision(rules, "grep", "fixture") == "allow"
        assert decision(rules, "external_directory", "/tmp/disposable/*") == "allow"
        delegates = agent_roles.PINNED_DELEGATES.get(name, set())
        for target in (*ROLES, "build", "plan", "advisor", "general", "explore", "unknown", "grader"):
            expected = "allow" if target in delegates else "deny"
            assert decision(rules, "subagent", target) == expected, (name, target, expected)
        todo = "allow" if name in agent_roles.PINNED_TODOWRITE_ROLES else "deny"
        assert decision(rules, "todowrite", "*") == todo, (name, "todowrite")
        editable = agent_roles.PINNED_PERMISSIONS[name] != "project-read"
        assert decision(rules, "edit", "ordinary.txt") == ("allow" if editable else "deny")
        browser = "allow" if name in agent_roles.PINNED_BROWSER_ROLES else "deny"
        assert decision(rules, "playwright_browser_navigate", "*") == browser, (name, "browser")
        for command, _, _, expected in CASES:
            assert decision(rules, "shell", command) == expected, (name, command, expected)
        if name in agent_roles.PINNED_REVIEWERS:
            for tool in ("webfetch", "websearch", "Expo_write", "context7_query", "future_mcp_write", "execute"):
                assert decision(rules, tool, "*") == "deny", (name, tool)
    for profile, name in PRESETS:
        agent = agents[name]
        assert agent["mode"] == "primary", (name, agent["mode"])
        assert agent["model"] == model_ref(*CLAUDE_PRESETS[profile]), (name, agent["model"])
        rules = agent["permissions"]
        assert decision(rules, "grep", "fixture") == "allow"
        assert decision(rules, "external_directory", "/tmp/disposable/*") == "allow"
        assert decision(rules, "shell", "git status --short") == "allow"
        assert decision(rules, "Expo_write", "*") == ("deny" if name in {"plan", "advisor"} else "allow")
        assert decision(rules, "subagent", "general") == "deny"
        assert decision(rules, "subagent", "build") == "deny"
        assert decision(rules, "subagent", "grader") == ("deny" if name in READ_ONLY_PRESETS else "allow"), name
        if name in {"plan", "advisor"}:
            assert decision(rules, "edit", "ordinary.txt") == "deny"
            assert decision(rules, "subagent", "task") == "deny"
            assert decision(rules, "subagent", "scout") == "allow"
    assert agents["title"]["model"]["id"] == "haiku", agents["title"]["model"]
    for name in ("title", "summary", "compaction"):
        assert decision(agents[name]["permissions"], "read", "ordinary.txt") == "deny", (name, "maintenance agent")
    print("PASS: shared policy, every role body and pin in agents.toml, restricted nested delegation, and five presets")


def verify_secret_rules(sandbox, agents):
    home = sandbox.home
    denied, readable = secret_paths.fixtures(home)
    protected_config = secret_paths.load_protected_config()
    protected = [file.replace("*", "") for file in protected_config["files"]]
    protected += [f"{directory}/nested/fixture" for directory in protected_config["dirs"]]
    name_globs = [glob for glob in secret_paths.load()["fileGlobs"] if not glob.startswith((".", "*"))]
    denied += [f"nested/prefix_{glob.replace('*', 'fixture')}" for glob in name_globs]
    denied += [os.path.relpath(path, sandbox.project) for path in denied if Path(path).is_absolute()]
    for name, agent in agents.items():
        if name in ("title", "summary", "compaction"):
            continue
        for fixture in denied:
            assert decision(agent["permissions"], "read", fixture) == "deny", ("opencode", name, fixture)
        for fixture in readable:
            assert decision(agent["permissions"], "read", fixture) == "allow", ("opencode", name, fixture)
        for target in protected:
            assert decision(agent["permissions"], "edit", str(home / target)) == "deny", ("opencode", name, target)
        assert decision(agent["permissions"], "edit", "../home/.config/opencode/AGENTS.md") == "deny"
        for directory in secret_paths.load_protected_config()["projectEditableDirs"]:
            assert decision(agent["permissions"], "edit", str(home / directory / "x")) == "deny", (name, directory)
        maintains = name in MAINTENANCE_AGENTS
        for target in PROJECT_MAINTAINED_ANYWHERE:
            expected = "allow" if maintains else "deny"
            assert decision(agent["permissions"], "edit", target) == expected, ("opencode", name, target, expected)
        for target in PROJECT_AGENT_FILES:
            expected = "ask" if maintains else "deny"
            assert decision(agent["permissions"], "edit", target) == expected, ("opencode", name, target, expected)
        for target in PROJECT_CONFIG_DENIED:
            assert decision(agent["permissions"], "edit", target) == "deny", ("opencode", name, target)
    print("PASS: secret file denies, readable env templates, and protected live configuration on every agent")
    print("PASS: project skills, Codex agents, and AGENTS.md editable, project agent files ask, project OpenCode "
          "config denied, and read-only agents refused")


def verify_config(home):
    config = json.loads((home / ".config/opencode/opencode.json").read_text())
    assert config["update"] == "disable" and config["share"] == "disabled"
    assert config["experimental"]["subagent_depth"] == 3
    assert config["experimental"]["todo"] is True
    assert config["permissions"][0] == {"action": "*", "resource": "*", "effect": "allow"}
    asks = [rule for rule in config["permissions"] if rule["effect"] == "ask"]
    unexpected = [rule for rule in asks if rule["action"] != "edit" or rule["resource"] not in AGENT_FILE_RULES]
    assert not unexpected, ("a global rule asks outside project agent files", unexpected)
    claude_deny = json.loads((home / ".claude/settings.json").read_text())["permissions"]["deny"]
    claude_bash = [rule[len("Bash("):-1] for rule in claude_deny if rule.startswith("Bash(")]
    missing = [glob for glob in claude_bash if decision(config["permissions"], "shell", glob) != "deny"]
    assert not missing, ("OpenCode lacks Claude Code bash denies", missing)
    servers = config["mcp"]["servers"]
    assert set(servers) == {"Expo", "Notion", "context7", "playwright"}
    assert all(server["codemode"] is False and server["disabled"] is False for server in servers.values())
    for name, variable in (("Expo", "EXPO_TOKEN"), ("context7", "CONTEXT7_TOKEN")):
        assert servers[name]["headers"]["Authorization"] == f"Bearer {{env:{variable}}}"
        assert servers[name]["oauth"] is False
    assert "oauth" not in servers["Notion"]
    browser = tomllib.loads((home / ".codex/agents/tester.toml").read_text())["mcp_servers"]["playwright"]
    assert servers["playwright"]["command"] == [browser["command"], *browser["args"]]
    cli = json.loads((home / ".config/opencode/cli.json").read_text())
    assert cli["attention"] == {"notifications": True, "sound": False}
    for plugin in GUARD_PLUGINS:
        assert (home / plugin).is_file(), f"{plugin.parent.name} plugin is not installed"


def main():
    with ci_common.rendered_sandbox("opencode-dotfiles-") as sandbox:
        run = functools.partial(run_command, env=sandbox.env, cwd=sandbox.project)
        version = run(["opencode", "--version"]).strip()
        print(f"CHECKING: {version}")
        verify_config(sandbox.home)
        # Resolve agents offline: the project config outranks the global one and switches every MCP server off.
        servers = json.loads((sandbox.home / ".config/opencode/opencode.json").read_text())["mcp"]["servers"]
        offline = {"mcp": {"servers": {name: {**entry, "disabled": True} for name, entry in servers.items()}}}
        (sandbox.project / "opencode.json").write_text(json.dumps(offline))
        resolved = json.loads(run(["opencode", "debug", "agents", "--standalone"]))
        (sandbox.project / "opencode.json").unlink()
        agents = {agent["id"]: agent for agent in resolved}
        verify_agents(sandbox.home, agents)
        verify_secret_rules(sandbox, agents)
        print("PASS: native config and agent loading")
        verify_task_runtime(run, sandbox)
        print("NOT VERIFIED: real model access, MCP authentication, browser operation, and terminal notifications")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"FAIL: {error.cmd}: {error.stderr}")
