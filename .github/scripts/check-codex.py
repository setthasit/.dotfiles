#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import queue
import subprocess
import threading
import tomllib

import agent_roles
import ci_common
import secret_paths

PROFILES = ("default", "smol", "slow", "plan", "advisor")


def run(command, env, cwd, check=True):
    result = subprocess.run(command, env=env, cwd=cwd, text=True, capture_output=True, timeout=30)
    if check and result.returncode:
        raise AssertionError(f"{command}: {result.stderr}")
    return result


def read_toml(path):
    return tomllib.loads(path.read_text())


def verify_render(home):
    codex_home = home / ".codex"
    for path in codex_home.rglob("*.toml"):
        read_toml(path)
    config = read_toml(codex_home / "config.toml")
    policy = (home / ".config/ai/AGENTS.md").read_text()
    autonomy = (ci_common.SOURCE / ".chezmoitemplates/autonomy-policy").read_text().strip()
    assert (codex_home / "AGENTS.md").read_text().startswith(policy)
    assert autonomy.startswith("## Autonomy\n") and autonomy in policy
    assert "policy" not in config.get("auto_review", {}), "built-in reviewer policy must remain active"
    assert config["approval_policy"] == "on-request"
    assert config["approvals_reviewer"] == "auto_review"
    assert config["default_permissions"] == ":danger-full-access"
    assert "sandbox_mode" not in config
    assert config["permissions"]["project-edit"]["network"]["enabled"] is True
    assert config["permissions"]["project-read"]["network"]["enabled"] is False
    assert config["permissions"]["project-edit"]["extends"] == ":workspace"
    assert config["permissions"]["project-read"]["extends"] == "project-edit"
    roles = agent_roles.load()
    rendered_roles = {path.stem for path in (codex_home / "agents").glob("*.toml")}
    assert rendered_roles == set(roles), ("Codex", "missing or extra roles", sorted(rendered_roles ^ set(roles)))
    for name, expected in roles.items():
        role = read_toml(codex_home / "agents" / f"{name}.toml")
        assert role["name"] == name
        assert role["model"] == expected["model"], ("Codex", name, "model", role["model"])
        assert role["model_reasoning_effort"] == expected["effort"], ("Codex", name, "effort")
        assert role["default_permissions"] == agent_roles.PINNED_PERMISSIONS[name], ("Codex", name, "permissions")
        skills, body = agent_roles.claude_definition(home, name)
        instructions = role["developer_instructions"]
        if skills:
            preamble, _, instructions = instructions.partition("\n\n")
            assert all(f"`{skill}`" in preamble for skill in skills), ("Codex", name, "skill preamble", preamble)
        assert instructions == body, ("Codex", name, "instructions differ from the Claude Code agent body")
        is_delegating = name in agent_roles.PINNED_DELEGATES
        assert role["agents"]["enabled"] is is_delegating, ("Codex", name, "delegation")
        servers = role.get("mcp_servers", {})
        assert ("playwright" in servers) == (name in agent_roles.PINNED_BROWSER_ROLES), ("Codex", name, "browser")
        if name in agent_roles.PINNED_REVIEWERS:
            assert role["web_search"] == "disabled"
            assert all(servers[server]["enabled"] is False for server in config["mcp_servers"])
    for name in PROFILES:
        profile = read_toml(codex_home / f"{name}.config.toml")
        assert profile.keys() == {"model", "model_reasoning_effort"}, ("Codex", "profile", name, profile)
    assert not (codex_home / "auth.json").exists()
    assert not (codex_home / "hooks.json").exists()
    assert not (codex_home / "rules/default.rules").exists()
    print("PASS: rendered config, shared policy, every role in agents.toml, pinned permissions and delegation, "
          "five profiles, and MCP placement")


def verify_rpc(env, project):
    rendered = read_toml(Path(env["CODEX_HOME"]) / "config.toml")
    messages = queue.Queue()
    with (Path(env["TMPDIR"]) / "app-server.stderr").open("w+") as errors:
        server = subprocess.Popen(
            ["codex", "app-server", "--strict-config"], env=env, cwd=project,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, text=True,
        )

        def receive():
            for line in server.stdout:
                messages.put(json.loads(line))
            messages.put(None)

        reader = threading.Thread(target=receive, daemon=True)
        reader.start()

        def read_errors():
            errors.seek(0)
            return errors.read().strip()

        def request(identifier, method, params):
            server.stdin.write(json.dumps({"id": identifier, "method": method, "params": params}) + "\n")
            server.stdin.flush()
            while True:
                message = messages.get(timeout=15)
                assert message is not None, f"app-server exited before replying: {read_errors()}"
                assert message.get("method") != "configWarning", message
                if message.get("id") == identifier:
                    assert "error" not in message, message
                    return message["result"]

        try:
            request(1, "initialize", {"clientInfo": {"name": "dotfiles-check", "version": "1"}})
            server.stdin.write('{"method":"initialized"}\n')
            server.stdin.flush()
            response = request(2, "config/read", {"includeLayers": True})
            config = response["config"]
            assert config["agents"]["max_concurrent_threads_per_session"] == 50
            assert config["model"] == rendered["model"]
            assert config["model_reasoning_effort"] == rendered["model_reasoning_effort"]
            assert config["approval_policy"] == "on-request"
            assert config["approvals_reviewer"] == "auto_review"
            assert config["default_permissions"] == ":danger-full-access"
            skills = request(3, "skills/list", {"cwds": [str(project)], "forceReload": True})
            discovered = {item["name"]: item for data in skills["data"] for item in data["skills"]}
            expected = ci_common.shared_skills()
            assert expected <= discovered.keys(), expected - discovered.keys()
            assert all(discovered[name]["enabled"] for name in expected)
        finally:
            server.terminate()
            server.wait(timeout=5)
            server.stdin.close()
            server.stdout.close()
            reader.join(timeout=5)
        errors_text = read_errors()
        assert not errors_text, f"app-server emitted configuration errors: {errors_text}"
    for profile in PROFILES:
        result = run(["codex", "--profile", profile, "mcp", "list", "--json"], env, project)
        servers = {item["name"]: item for item in json.loads(result.stdout)}
        assert set(servers) == {"Expo", "Notion", "context7"}
        assert servers["Expo"]["transport"]["bearer_token_env_var"] == "EXPO_TOKEN"
        assert servers["context7"]["transport"]["bearer_token_env_var"] == "CONTEXT7_TOKEN"
    print("PASS: pinned CLI strict config loading, custom-agent discovery, shared skills, and profile loading")


def verify_sandbox(env, project):
    readable = project / "ordinary.txt"
    readable.write_text("disposable fixture\n")
    denied_fixtures, env_templates = secret_paths.fixtures(env["HOME"])
    # The pinned Codex CLI rejects `read` on a glob path, so env templates stay under the `.env.*` deny.
    denied_paths = [project / fixture for fixture in denied_fixtures + env_templates]
    for path in denied_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("disposable placeholder\n")
    command = ["codex", "sandbox", "--cd", str(project), "--permission-profile"]
    result = run([*command, "project-edit", "/bin/cat", str(readable)], env, project, check=False)
    assert result.returncode == 0, f"sandbox unavailable: {result.stderr}"
    for profile in ("project-edit", "project-read"):
        for path in denied_paths:
            denied = run([*command, profile, "/bin/cat", str(path)], env, project, check=False)
            assert denied.returncode != 0 and not denied.stdout, ("codex", profile, path, denied)
        scratch_file = str(Path(env["TMPDIR"]) / f"{profile}.txt")
        run([*command, profile, "/usr/bin/touch", scratch_file], env, project)
    writable = str(project / "writer.txt")
    run([*command, "project-edit", "/usr/bin/touch", writable], env, project)
    denied = run([*command, "project-read", "/usr/bin/touch", str(project / "reader.txt")], env, project, check=False)
    assert denied.returncode != 0, "read-only role could write project files"
    for path in [".claude/skills/fixture/SKILL.md", "AGENTS.md"]:
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        run([*command, "project-edit", "/usr/bin/touch", str(project / path)], env, project)
    for path in [".codex/agents/grader.toml", ".agents/skills/fixture/SKILL.md"]:
        target = project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        denied = run([*command, "project-edit", "/usr/bin/touch", str(target)], env, project, check=False)
        assert denied.returncode != 0, f"project-edit lost the :workspace metadata protection: {path}"
        run([*command, ":danger-full-access", "/usr/bin/touch", str(target)], env, project)
    for path in ["config.toml", "rules/managed.rules", "agents/task.toml", "AGENTS.md", "slow.config.toml"]:
        denied = run([*command, "project-edit", "/usr/bin/touch", str(Path(env["CODEX_HOME"]) / path)], env, project, check=False)
        assert denied.returncode != 0, f"live safety config was writable: {path}"
    print("PASS: optional sandbox secret denies, project writes, read-only roles, temp writes, and protected config")
    print("PASS: project skills and AGENTS.md writable under project-edit, project .codex and .agents writable only "
          "with full access")
    print("FULL ACCESS: default session and writer roles have no filesystem or network sandbox")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-sandbox", action="store_true", help="Check config and policy only. Filesystem enforcement remains unverified.")
    args = parser.parse_args()
    with ci_common.rendered_sandbox("codex-dotfiles-") as sandbox:
        env = {**sandbox.env, "CODEX_HOME": str(sandbox.home / ".codex")}
        version = run(["codex", "--version"], env, sandbox.project).stdout.strip()
        print(f"CHECKING: {version}")
        verify_render(sandbox.home)
        verify_rpc(env, sandbox.project)
        if args.skip_sandbox:
            print("NOT VERIFIED: filesystem sandbox enforcement (--skip-sandbox)")
        else:
            verify_sandbox(env, sandbox.project)


if __name__ == "__main__":
    main()
