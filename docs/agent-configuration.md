# Agent configuration

One policy file reaches three agent hosts: Claude Code (the default), Codex, and OpenCode.
`chezmoi apply` renders every host file from the sources below. Paths are relative to the repo root. A path that starts with `~` is a rendered file.

## How it fits

- **Policy.** `home/dot_config/ai/AGENTS.md.tmpl` renders to `~/.config/ai/AGENTS.md`. Each host file includes the whole policy, then adds a host map that translates the policy's terms into that host's tools:
  - Claude Code: `home/dot_claude/CLAUDE.md.tmpl` renders `~/.claude/CLAUDE.md`
  - Codex: `home/private_dot_codex/AGENTS.md.tmpl` renders `~/.codex/AGENTS.md`
  - OpenCode: `home/dot_config/opencode/AGENTS.md.tmpl` renders `~/.config/opencode/AGENTS.md`
- **Autonomy rules.** `home/.chezmoitemplates/autonomy-policy` is included in each host's agent instructions. Codex uses its built-in automatic review policy. A system administrator can add to it with `guardian_extra_policy` in Codex's managed requirements.
- **Roles.** Each role's description, skill list, and instructions live once, in `home/dot_claude/agents/<role>.md.tmpl`. The Codex and OpenCode role files render from it through `home/.chezmoitemplates/agent-definition`, which turns the `skills:` list into a first line "Load the ... skills before you start." `task` and `task-light` share the body `agent-task-body.md`. `reviewer` and `ship-reviewer` share `agent-reviewer-body.md`.
- **Skills.** `home/dot_agents/skills/` renders to `~/.agents/skills/`. Codex and OpenCode read that directory. Claude Code reads only `~/.claude/skills/`, so each skill gets a symlink there. The directory itself stays real because Claude Code writes claude.ai-synced skills into `~/.claude/skills/synced/`.

| `home/.chezmoidata/` file | Feeds |
|---|---|
| `agents.toml` | Codex and OpenCode role files: model, effort, permission profile, and the `reviewer`, `browser`, `delegates`, and `todowrite` flags. Its `[playwright]` table is the browser MCP (Model Context Protocol) command on all three hosts |
| `mcp.toml` | The MCP servers on every host: Claude Code's script `home/run_onchange_after_40-claude-mcp.sh.tmpl`, `~/.codex/config.toml`, `~/.config/opencode/opencode.json` |
| `forbidden.toml` | Destructive commands every host denies: Claude Code and OpenCode bash denies, Codex `~/.codex/rules/managed.rules` |
| `sensitive-paths.toml` | Secret paths: Claude Code read denies, OpenCode read, edit, and external-directory denies, Codex sandbox denies. Its `readable` list keeps `.env.example`, `.env.sample`, and `.env.template` readable on Claude Code and OpenCode |
| `protected-config.toml` | Live agent config that Claude Code and OpenCode refuse to edit, so an agent changes the source instead. It includes the writer-checks allow list and `~/.agents/hooks/` |

## Common changes

Run `chezmoi apply` after each change, then restart the host. A running session keeps the config it loaded.

**Edit a policy rule**

1. Edit `home/dot_config/ai/AGENTS.md.tmpl`. A rule for one host only goes in that host's map.
2. Keep the rendered policy under `POLICY_BYTE_CEILING` in `.github/scripts/check-claude.py`. Measure it with `chezmoi execute-template < home/dot_config/ai/AGENTS.md.tmpl | wc -c`.
3. Run `./.github/scripts/check-em-dash.sh`.

**Add a skill**

1. Create `home/dot_agents/skills/<name>/SKILL.md`. Load the `writing-for-agents` skill first. A script needs the `executable_` name prefix.
2. Add `home/dot_claude/skills/symlink_<name>.tmpl` with the single line `{{ .chezmoi.homeDir }}/.agents/skills/<name>`.

Only a skill that applies to every project belongs here. A skill for one stack lives in that project's repo. To remove a skill, delete its directory and its symlink file, then add `.agents/skills/<name>` and `.claude/skills/<name>` to `home/.chezmoiremove`.

**Add a role**

1. `home/dot_claude/agents/<role>.md.tmpl`: frontmatter `name`, `description`, `model`, `effort`, `skills`, and `tools` or `disallowedTools`. A role that waits on long runs adds `experimental.cacheTtl: 1h`. A browser role includes `agent-playwright.yaml` in its frontmatter, as `tester.md.tmpl` does.
2. `home/.chezmoidata/agents.toml`: a `[roles.<role>]` table. Add the role to the coordinator's `delegates` if plans should dispatch it.
3. `home/private_dot_codex/agents/<role>.toml.tmpl` and `home/dot_config/opencode/agents/<role>.md.tmpl`: one line each. Copy a sibling and change the name.
4. The count of "thirteen custom roles" in "Subagents" in `home/dot_config/ai/AGENTS.md.tmpl`.
5. `.github/scripts/agent_roles.py`: the `PINNED_*` sets the role belongs to.
6. `.github/scripts/check-claude.py`: `SECURITY_SKILL_AGENTS` for a writer or judge, `SUMMARY_ONLY_AGENTS` for a role that only reports.
7. `home/dot_agents/skills/implement-plan-execution/SKILL.md`: the "Role → agent" table, if plans should use the role.
8. The host maps, where they name a set of roles: the browser row in `home/dot_claude/CLAUDE.md.tmpl`, and "eleven leaf roles" in `home/dot_config/opencode/AGENTS.md.tmpl`.
9. The roles table below.

**Add an MCP server**

1. Add an entry to `home/.chezmoidata/mcp.toml` with `name`, `url`, and `tokenEnv` when the server takes a bearer token.
2. Export the token in `~/.bashrc.local` and list it in `home/dot_bashrc.local.example`.
3. Apply, then log in to an OAuth server on each host (see [MCP and auth](#mcp-and-auth)).
4. Update the expected server list the CI steps "Validate Codex configuration and permissions" and "Validate OpenCode configuration and permissions" compare against.

The three reviewer roles and `verifier` get no MCP access on any host. On Codex, `reviewer = true` disables each `mcp.toml` server by name in their role files, so a new shared server needs no extra step. Claude Code and OpenCode reviewers deny every MCP tool. A server that a project adds in its own Codex config is not disabled for the Codex reviewers. Nothing in this repo handles that case.

**Change a model or effort**

- Claude Code role: `model` and `effort` in its agent file. Use the aliases `opus`, `sonnet`, and `haiku`, so a new release needs no edit. Fable has no alias and keeps its exact ID, `claude-fable-5-2`.
- Claude Code session: `model` and `modelSettings` in `home/dot_claude/settings.json.tmpl`. Key an effort by alias. CI fails on an exact ID for opus, sonnet, or haiku.
- Codex role: `model` and `effort` in `agents.toml`.
- OpenCode role: the Claude Code role's agent file. OpenCode renders its `model` and `effort` as `claude-agent/<model>#<effort>`, so one edit moves both hosts.
- Codex profile: `home/private_dot_codex/<name>.config.toml`.
- OpenCode preset: `[opencodePresets.<name>]` in `agents.toml`. They follow Claude Code's session tiers. The `title` agent runs `claude-agent/haiku` in `home/dot_config/opencode/opencode.json.tmpl`.
- Add a line to [Decisions](#decisions) with the reason.

**Bump the Playwright pin**

Edit the version in `args` under `[playwright]` in `agents.toml`. All three hosts render from it. `npx` fetches the new version on first use.

**Adopt settings drift**

- Claude Code rewrites `~/.claude/settings.json` when `/model`, `/effort`, `/advisor`, or a "don't ask again" answer saves a value. The source is a template because it holds home paths, so `chezmoi re-add` skips it. Read `chezmoi diff ~/.claude/settings.json` and merge by hand into `home/dot_claude/settings.json.tmpl`. Move an effort saved under an exact model ID to its alias key.
- Codex saves project trust and preferences in `~/.codex/config.toml`, which is managed. `chezmoi apply` overwrites them. Read `chezmoi diff ~/.codex/config.toml` first and move what you want to keep into the source.
- OpenCode: read `chezmoi diff ~/.config/opencode` before you apply.

## Roles and models

| Role | Claude Code and OpenCode | Codex | Codex permissions | Notes |
|---|---|---|---|---|
| `task` | opus, high | gpt-6.1-sol, high | full access | 1h cache |
| `task-light` | sonnet, high | gpt-6.1-terra, high | full access | 1h cache |
| `sonic` | haiku, medium | gpt-6-luna, medium | full access | |
| `uxui-designer` | opus, high | gpt-6.1-sol, high | full access | browser, 1h cache |
| `scout` | sonnet, medium | gpt-6.1-terra, medium | `project-read` | |
| `reviewer` | opus, high | gpt-6.1-sol, high | `project-read` | no MCP, no web, 1h cache |
| `ship-reviewer` | opus, xhigh | gpt-6.1-sol, xhigh | `project-read` | no MCP, no web, 1h cache |
| `security-reviewer` | opus, xhigh | gpt-6.1-sol, xhigh | `project-read` | no MCP, no web, 1h cache |
| `verifier` | haiku, medium | gpt-6-luna, medium | `project-read` | no MCP, no web |
| `tester` | sonnet, high | gpt-6.1-terra, high | `project-read` | browser, 1h cache |
| `uxui-design-review` | opus, high | gpt-6.1-sol, high | `project-read` | browser, 1h cache |
| `planner` | opus, xhigh | gpt-6.1-sol, xhigh | `project-edit` | spawns `scout` |
| `coordinator` | opus, high | gpt-6.1-sol, high | `project-edit` | spawns the eleven roles above it |

"Full access" is Codex's `:danger-full-access`. "1h cache" is `experimental.cacheTtl: 1h` on Claude Code.
Writers and the three reviewers preload the `clean-code` and `application-security` skills. `planner` preloads `implementation-plan-creator`. `coordinator` preloads `implement-plan-execution`. It reads the `clean-code` skill's `references/review-scoring.md` as the rubric and turns the judges' findings into a decision with `implement-plan-execution/references/scoring.md`.

| Session | Claude Code | OpenCode (`opencode --agent <name>`) | Codex (`codex --profile <name>`) |
|---|---|---|---|
| Default | opus, high | `build`: opus, high | `default`: gpt-6.1-sol, high |
| Light | `/model sonnet`, saved at medium | `smol`: sonnet, medium | `smol`: gpt-6.1-terra, medium |
| Hard | `/effort xhigh` for the session | `slow`: opus, xhigh | `slow`: gpt-6.1-sol, xhigh |
| Advisor or planning | Off by default. `claude --advisor fable` turns it on for one session. `/model fable` is saved at xhigh | `plan` and `advisor`: fable, xhigh | `plan` and `advisor`: gpt-6-astra, xhigh |

A Codex profile sets only the session model and effort. Each role keeps its own pin. `--profile plan` does not select Codex's interactive Plan mode. OpenCode's `plan` and `advisor` presets cannot edit files, can spawn only `scout`, `reviewer`, and `security-reviewer`, and deny the Expo and Notion tools.

## Permissions and enforcement limits

No host has managed ask rules or command allowlists. Claude Code's one allow exception is file reads of the shared skills, listed below. Each host denies the `forbidden.toml` commands plus a fixed list of machine, credential, and default-branch push commands. Claude Code and OpenCode take that list from `home/.chezmoitemplates/bash-deny-globs`. Codex has its own in `home/private_dot_codex/rules/managed.rules.tmpl`. `.github/scripts/command_tiers.py` holds sample commands and each host's expected decision, so add a row when you change a deny. A deny list cannot cover effects hidden in a script or SQL, every executable path, or every option order. Agent instructions are not an enforcement boundary.

**Shell reads are not sandboxed.** Claude Code runs with `sandbox.enabled: false`. Its read denies stop the file tools, not Bash, so `cat ~/.bashrc.local` is not blocked. The Codex session and its writer roles run with full access, which has no secret denies. This is a deliberate trade for fewer prompts. On Codex, `planner`, `coordinator`, and the read-only roles stay sandboxed. Claude Code roles share the session's setting.

**Protected live config.** `protected-config.toml` lists the agent config that chezmoi renders. Claude Code and OpenCode deny file edits there. The list also holds the writer-checks allow list, `~/.config/ai/writer-checks.allow`, and `~/.agents/hooks/`, so their file-tool edits are denied. Claude Code and OpenCode also deny a shell command whose text spells the allow list's name, `writer-checks.allow`, literally. Every other shell write to a protected path is not blocked. A shell write to the hook is never refused, whatever it names, and shell writes to the rest of the list are not blocked either. A glob or a name built inside an interpreter reaches the allow list. A file-tool edit of the hook's source in this repo, or a new source file for the allow list, then `chezmoi apply`, installs it, because no edit deny matches a `dot_` source path. All of this stays possible until an OS-level write control lands. On Codex, the sandboxed roles see the Codex config files and the policy as read-only, and full-access commands see no protection.

**Claude Code**

- `defaultMode: auto`: the classifier reviews eligible actions. `autoMode.soft_deny` is only `$defaults`.
- The only allow rules are `Read(~/.claude/skills/**)` and `Read(~/.agents/skills/**)`. Allow rules resolve before the classifier, so a coordinator reads a skill reference without a prompt. They cover the file-read tool only, not `cat` in Bash. `check-approvals.py` fails on any other allow rule.
- Claude Code applies deny, then ask, then allow, whatever the order in the file.
- Denied subagent types: `general-purpose`, `claude`, `Explore`, and `Plan`. They inherit the session model and effort, which the roles exist to avoid.
- A `!` exception cannot carve a file out of an absolute `//**` rule. So `.env.*` is denied only by the project-relative `Read(.env.*)`, and a `.env.local` outside the session directory has no read deny.
- In a Bash rule, a trailing ` *` also matches the bare command when it is the rule's only wildcard.

**Codex**

- `agents.max_concurrent_threads_per_session` gives the agent tree 50 spawned-thread slots, excluding the main thread. Codex's V2 backend ignores `agents.max_depth`, so this setting does not enforce a nesting limit.
- `project-edit` extends `:workspace` with network access, secret denies, and read-only Codex config and policy files. `project-read` extends it, makes the workspace read-only, and turns off command network access.
- `approval_policy = "on-request"` sends eligible requests to automatic review. A full-access command requests no approval, so automatic review never sees it. MCP and explicit approval requests still go through it.
- `rules/managed.rules` holds only `forbidden` entries. A forbidden match wins over a saved local allow rule.
- Rules match literal command prefixes. They cannot enforce a suffix, a refspec like `feature:main`, `git -C dir push`, or an effect hidden in a script. Credential protection for unsandboxed commands depends on the shared policy.
- The sandbox denies `**/.env.*`, and the CLI rejects a `read` rule on a glob path. So `.env.example` and the other env templates stay unreadable on Codex.
- MCP and browser processes do not inherit the command sandbox.

**OpenCode**

The config uses OpenCode 2's native format: one ordered `permissions` list in `opencode.json`, and a `permissions` list in each role file's frontmatter.

- The last matching rule wins. OpenCode's own base rules come first, then the global list, then the agent's. A catch-all allow opens the global list and the denies come last. A rule matching nothing falls back to `ask`.
- The actions are `shell`, `edit` (which covers `patch`), `read`, `subagent`, `todowrite`, `external_directory`, and `<server>_<tool>` for MCP tools. V1's `bash`, `task`, `doom_loop`, and `lsp` actions are gone.
- OpenCode has no automatic safety reviewer and no filesystem or network sandbox. It runs no language server either.
- The read-only roles (`scout`, the three reviewers, `verifier`, `tester`, `uxui-design-review`) have no file-edit tools but allow every shell command outside the deny list. Only Codex's sandbox enforces read-only for shell commands.
- File-read denies do not cover content search, the shell, or MCP tools.
- Project config and agent permissions can override the global rules.
- `--auto` approves only what no rule denies, and a saved "always" approval never overrides a configured deny. Omarchy's `c` alias runs `opencode --auto`.
- Every MCP server sets `codemode: false`, so each MCP tool stays a direct tool under its own `<server>_<tool>` rule instead of running through Code Mode's `execute`.
- `experimental.subagent_depth` allows three layers below the main session. The thirteen managed roles still use lead → planner/coordinator → leaf. `general` and `explore` are off. `experimental.todo` turns on `todowrite`, which only `coordinator` may use.
- Subagent calls return a session ID immediately. Completed reports arrive later as background messages.
- OpenCode 2 checks the caller's `subagent` rules, refuses a resume of a session that is not the caller's child, and does not expand `@` mentions in a subagent prompt. It does switch a resumed child to whichever agent the call names, so a planner's session could continue as a coordinator. `home/dot_config/opencode/plugins/subagent-guard/index.js` refuses that resume, and refuses a `model` argument so each role keeps its configured model.
- `cli.json` belongs to the terminal client, and Omarchy sets its theme there. `modify_cli.json` merges in only `attention`: notifications on, sound off.
- Web search asks you to pick a provider on first use and remembers it.
- Quit and restart OpenCode after a config change. OpenCode's own status display replaces the custom status line.

## MCP and auth

`mcp.toml` declares Expo (`EXPO_TOKEN`), Notion (OAuth), and `context7` (`CONTEXT7_TOKEN`).

| Host | Registration | Log in after the first apply |
|---|---|---|
| Claude Code | Script 40 runs `claude mcp add --scope user` into `~/.claude.json` and stores `${VAR}` literally | Notion through `/mcp` |
| Codex | `mcp_servers` in `config.toml` with `bearer_token_env_var`. Write tools go to automatic review | `codex login`, then `codex mcp login Notion` |
| OpenCode | `mcp.servers` in `opencode.json`, with `Bearer {env:VAR}` headers and OAuth off for token servers | `claude auth login`, `/connect` for Claude Agent, then `opencode mcp auth Notion` |

Script 40 compares each server with its entry in `~/.claude.json` by URL and `Authorization` header. It adds a missing server, re-registers a changed one, and skips an unchanged one, because re-registering clears its OAuth login. A server deleted from `mcp.toml` stays registered. Remove it with `claude mcp remove --scope user <name>`.

Playwright runs headless with a throwaway profile (`--headless --isolated`) and writes screenshots to `/tmp/agent/playwright`. On Claude Code and Codex, only `tester`, `uxui-designer`, and `uxui-design-review` start it, as an MCP server in their own role files. OpenCode has no per-agent MCP process config, so it connects Playwright globally and allows its tools only for those three roles.

## Claude Code extras

- **Status line.** `home/dot_claude/statusline.sh` reads `git status` and passes the session JSON to `statusline.jq`. The row shows session time, model and effort, path, branch with `+staged *unstaged ?untracked`, cost, a context gauge, the context window size, and the session name. Colours are terminal palette slots, so the active Omarchy theme decides them. The icons need a Nerd Font. A narrow terminal truncates the session name first, then shortens the path to its last directory.
- **plan-band mod.** `home/dot_claude/mods/plan-band/` renders to `~/.claude/mods/plan-band`, and `CLAUDE_CODE_PLUGIN_DIRS` in `settings.json` loads it in every session. It shows a band above the prompt with a checkbox plan's phase and parts, the `progress.md` ledger, running agents, and usage-limit pace. It sends a notification when a part is done, a phase ships, the usage pace worsens, or the run pauses, stops, or waits on you. After a usage limit resets, it asks an open plan run to continue. `/plan-band` takes `use <plan dir>`, `pane`, `hide`, `show`, `resume`, and `auto-resume on|off`. Its pane also lists every phase file with its state: shipped, current, not shipped, started, detailed, or outline. Its pane opens when an interactive session starts, unless `openPaneAtStart` is off in `/config`. Its tests in `tests/` use `claude-code/testing`, and CI runs them with `claude plugin test`.
- **meter mod.** `home/dot_claude/mods/meter/` renders to `~/.claude/mods/meter`, and `CLAUDE_CODE_PLUGIN_DIRS` loads it after plan-band. It adds one line above the prompt, under the plan band, with cache hit rate, guard blocks, and session spend. It lists running agents only while no plan is tracked, because the plan band already lists them. `/meter` opens a pane with five tabs: Costs, Timeline, Context, Guards, and History. Costs prices each role's tokens at list price, then scales the role costs to the session total Claude Code reports. History keeps 30 days of session records in the mod's store and compares two models used by one role once each has 5 runs. Its guards block a commit subject without `[AI]` or over 50 characters, skipped git hooks, and force push. The guards are advisory. The `permissions` deny rules stay the boundary. Its options are `guards`, `budgetUsd`, and `openPaneAtStart` in `/config`. The last opens its pane when an interactive session starts. CI runs its tests with `claude plugin test`.
- **Writer checks (experiment).** `task`, `task-light`, `uxui-designer`, and `sonic` run `~/.agents/hooks/writer-checks.sh` when they stop. The repo's own `.agents/writer-checks.sh` is repo code, so the hook runs it only when the main repo root is a line in `~/.config/ai/writer-checks.allow` and the checkout has that script, executable. The main repo root decides, so a worktree counts by its main repo. A worktree runs checks only when it sits at `<main root>/.claude/worktrees/<name>` and git lists it as a worktree of that repo. A worktree made anywhere else runs no checks, and neither does a worktree of an unlisted repo, even if its own path is on the list. The script gets the changed paths on stdin, one per line, and exits non-zero on a failure. In a task worktree on a detached HEAD, those paths also include the files in the worktree's own commits that no branch holds yet. The hook then sends its last 40 lines back to the writer once, so the writer fixes it before the judges start. `writer-checks.sh --status [dir]` prints `on: <main root>` or `off: <reason>` by the same gate, runs no check, and writes nothing. Plan setup runs it to decide whether writer checks are on. With writer checks on, `implement-plan-execution` skips the per-batch verifier and runs the full suite once in the part check. Turning them on also switches plan runs to rolling dispatch when the host reports spawns in the background. The hook's tests are in `tests/test_writer_checks.py`. The `repo-readiness` skill, run on the owner's request, writes a repo's `.agents/readiness.md`: the related-test command, the parallel suite command with its measured baseline, the flags that list the slowest tests and run tests in random order, the stop checks, the measured worktree setup time, whether tasks get worktrees, how each worktree gets its own ports and data, the setting that keeps test output short, and the checks that need the machine alone. A line it could not establish reads `not established`. Plan setup reads the file as data.
- **Writer checks on other hosts.** Codex and OpenCode have no configured writer stop hooks. They skip the opt-in probe and keep one full-suite VERIFY per batch.
- **Task worktrees.** Plan setup chooses task worktrees once per session when dispatch is rolling, which needs writer checks on, the host map names a worktree spawn, and the repo's `.agents/readiness.md` has an `Isolation:` line reading `task worktrees`. Otherwise writers share one tree. Only Claude Code's host map names a worktree spawn, so Codex and OpenCode always share one tree. Each writer, and the part's cleanup writer, goes out as a worktree spawn, detaches HEAD at the phase tip the coordinator names, and commits its task there. Judges read the task's commit range with `git diff <base>..<tip>` from the coordinator's checkout and never enter the worktree. A fix round adds a new commit. The coordinator lands passed tasks in pass order: `git cherry-pick --no-commit` of the range, then one path-scoped commit per task. It removes the worktree only when `git status` there is clean and HEAD is the last reported tip, and never with `--force`. Otherwise it keeps the worktree and names it in the part report. A cherry-pick conflict goes back to the same writer, who rebases onto the current tip, and a judge reviews only the resolution. A second conflict on the same task holds it and the coordinator asks the owner, while other tasks keep moving. Up to three tasks that name the same files, each blocked only by the one before, form a chain. One writer takes a chain in order in one worktree, and its tasks land in chain order. Chain tasks that share a landing range land together as one commit. A lane's task worktrees also sit under the main root's `.claude/worktrees/`, beside the lane's own worktree. The lead brings back only the lane's worktree and leaves its task worktrees to the lane's coordinator. A stopped run keeps every task worktree that still holds work and names it in the report.
- **Editor bridge.** In `nvim`, `codecompanion.nvim` chats through its `claude_code` adapter, which runs `claude-agent-acp`. mise installs the bridge version pinned in `home/dot_config/mise/config.toml`, beside the `claude` pin. `<leader>aa` toggles the chat, and on a visual selection it adds that code to the chat.
- **Other settings.** Thinking summaries are on, and commit and PR attribution is empty. Notifications use OSC 9 (`iterm2`), the escape Codex also sends, which foot and Ghostty both show. `theme` is `custom:omarchy`, the theme file `omarchy theme set` writes to `~/.claude/themes/omarchy.json`.

## Decisions

- 2026-10-01: The advisor is off by default. Every subagent inherits it and each call re-reads the whole transcript, so as a default it was two thirds of a plan run's cost.
- 2026-10-10: Agents that wait get a 1-hour prompt cache. With the 5-minute default, each wait re-wrote the whole context, which was 44% of one measured plan run's cost. A 1-hour write costs 2x input instead of 1.25x, so short-lived agents keep the default.
- 2026-10-10: `tester` tried haiku and went back to sonnet the same day. Haiku cost about 5% as much, but it ran more turns, applied the brief too rigidly, and deleted its evidence. Do not retry without a newer Haiku release.
- 2026-10-13: `planner` moved from fable to opus. In a blind comparison on one phase, both judges ranked two Opus plans above two Fable plans on correctness against the code. Opus cost about $6.50 to $7.00 per plan against $7.80 to $10.80 for Fable.
- 2026-10-13: `ship-reviewer` gets the 1-hour cache. It waits 8 to 10 minutes at a time on full suite runs, so in two measured phases each wake re-wrote about 200k tokens, $7 to $15 per ship review. `reviewer` keeps the default because the higher price of its ordinary writes would outweigh the rewrites it saves.
- 2026-10-14: The batch VERIFY step moved from `reviewer` to a new `verifier` role on haiku. It only runs commands and copies their results, so it needs no judge model or preloaded skills. Over 30 days it ran 126 times on opus for about $50. It keeps the 5-minute cache because a rewrite of its short context on haiku costs little. Compare its first reports against a `reviewer` run of the same batch before trusting it, given the `tester` result above.
- 2026-10-17: `tester` gets the 1-hour cache. A replay of phases 11 to 16 of one game project put Tester cost at $72 with it against $85 as run, because Testers wait on long game launches.
- 2026-10-17: Plan runs change after eight measured phases, which took 137 hours of coordinator time. Writers run only related tests, and VERIFY is the batch's one full-suite run. Test runs were 29% of the time. Part reviews run only for parts with a task on the security surface. All 3 of 12 Part reviews that found something were such parts. A ship-fix part may go over the three-part cap without asking. Writers return a short report and keep the full one in the plan directory.
- 2026-11-02: `reviewer` and `uxui-designer` get the 1-hour cache, reversing the 2026-10-13 call for `reviewer`. Fix rounds resume them after long gaps, and two measured runs net about $19 per run with it.
- 2026-11-02: The deep security review moved from each task to phase ship, with `Security:` Acceptance lines bounded by a `## Security scope` in requirements. Fix rounds and re-review were 53% of one measured run, and on its security tasks nearly every blocker came from the spec judge too, so the review and the acceptance line had to move together. Task review still blocks a missing control. A `Risk:` task gets an approach check before code, which closes the gap of finding a design flaw late. Re-review now runs only the judges with a selected finding, and a ship rerun judges only what changed.
- 2026-11-02: A lead may run two independent phases at once, one worktree each, after a `reviewer` fails to refute the pair across code, data, generated output, tests, runtime, browser, machine, external services, behaviour, and setup. Doubt means serial. Probes showed a worktree agent's children stay in its worktree, it cannot write to the main checkout, and it cannot enter another worktree. So each part gets a fresh worktree, takes over the branch, copies the plan in, and the lead brings it back. Only Claude Code has a worktree spawn in its host map, so Codex and OpenCode stay serial.
- 2026-11-02: Claude Code auto memory is off in every session. Its notes went stale quickly and gave agents wrong facts, and agents working from the current code do better. Codex's `memories` feature is off by default, and no role sets a `memory` field.
- 2026-11-02: `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` is 50, up from the default 20. Serial plan runs peaked at 13 agents, but two parallel phases could reach about 26, and a refused spawn tells the agent not to retry. The setting is a ceiling and starts no extra agents. `plan-band` reads lane plan files and ledgers from `.claude/worktrees/`, and ignores `status --phase` calls, so a lane cannot retarget the band.
- 2026-11-09: The Fable effort key moved to `claude-fable-5-2`. Claude Code 2.1.321 made Fable 5.2 the default Fable model, and it costs $8 / $40 per MTok against $10 / $50 for Fable 5.1.
- 2026-11-09: Plan runs dispatch rolling, with up to ten writers at once and parts of up to ten leaves, wherever writer checks are on and the host reports spawns in the background. Writers overlapped only 1.22 and 1.26 at a time in two measured sessions, although the plans had waves of 7 to 9 leaves with disjoint files. A batch waits for every writer to report before the next one starts, and rolling dispatch starts the next leaf as soon as a task closes.
- 2026-11-09: A plan task closes once its review holds no blocker, no material finding, and no unverified coverage. Its minors and nits wait for one cleanup per part. One writer gets the whole list, a review checks that closed list, and the writer gets at most one send-back. Across three executed plans, 123 of 258 tasks passed their first review, 87 of 110 FIX decisions had nothing worse than a minor, and the last PASS of each task still left 187 minors and 256 nits in the code. The change is Claude Code only. Codex and OpenCode keep the 95-point close, and the 95-point score is still recorded.
- 2026-11-10: On Claude Code, a plan writer checks its diff against the list its judge applies before it reports. It proves each test for new behaviour with a failing line from before the change and a passing line after. For a change with no new behaviour, it names the tests that pass before and after. The coordinator asks for a missing line before any judge starts. In two measured sessions, 54% and 37% of writer time came after a follow-up message, and across three executed plans 135 of 258 tasks failed their first review. Codex and OpenCode keep today's writer report.
- 2026-11-10: Writer checks follow a worktree to its main repo, so a plan run's writers keep their stop checks after moving into worktrees. Claude Code and OpenCode deny file-tool edits to the allow list and the hook, and a shell command that names the allow list literally. Every other shell write to a protected path, a source edit followed by `chezmoi apply`, and every Codex full-access command stay possible until an OS-level write control lands. A plan `Files` path that leaves the repo fails lint. Plan runs move writers into worktrees, and the allow list is the one gate on the repo code the hook runs. Before this, any agent's file edit could widen it.
- 2026-11-10: In a repo whose `.agents/readiness.md` chooses task worktrees, each Claude Code plan writer works and commits in its own worktree, and passed work reaches the phase branch as one commit per task. In a shared tree, a full-suite run needed every writer stopped, a fix round's snapshot sat in the shared index, and a red run could trip on a sibling's half-written file. Writers overlapped only 1.22 and 1.26 at a time in two measured sessions.
- 2026-11-10: A plan puts an interface that two or more tasks share in a contract task, and only its consumers wait on it. A published interface, a storage shape, or a seam is designed four ways before the plan picks one. A test that spans several tasks is written blind against the contract, lands failing for a stated reason, and must pass before its part ends. `plan_check.py shape` prints a phase's waves, longest chain, and widest set of tasks with disjoint files, and lint warns when every task waits on the one before. In two measured sessions writers overlapped only 1.22 and 1.26 at a time, and one writer ran alone for 82% and 78% of writer time.
- 2026-11-10: On Claude Code, a lead starts a phase on the branch of the phase it depends on once that phase's ship review starts, in a worktree lane of its own. This needs the earlier phase to run with task worktrees in the main checkout, and a `reviewer` to find no clash in runtime, browser, machine, external services, or setup. `plan_check.py status` prints `stackable: <phase> on <phase>` from the ledger. The stacked lane merges the earlier branch at each part start, and `main` once that phase merges. It never rebases, and its pull request targets `main`. A stopped ship stops what was built on it. Two phases at once take at most five tasks in flight each, through `status --rolling --cap 5`. Without this, the next phase waits through the earlier phase's ship review, its fix tasks, and its merge. The cost accepted is up to one part redone when the ship changes a design.
- 2026-11-10: On Claude Code, a lead turns craft gaps beyond the quality bar into fix tasks without asking. It takes up to six on a phase that changed a surface a person operates, in the order a user of the reference product would notice them, and up to two code-quality or operator gaps on a backend phase. A gap that needs a requirement change, or sits past the budget, goes to the final report. In one plan run, the craft passes of five phases left 30 gaps waiting for the owner's triage.
- 2026-11-10: On Claude Code, a plan coordinator in rolling dispatch runs `plan_check.py mark` in each turn that receives or sends subagent work. The script writes the time and appends each agent's start or end to `times-phase-<N>.log` in the plan directory. `plan_check.py numbers <plan dir>` prints, for each phase, its closed tasks, active wall-clock per closed task, idle gaps, writers at once beside the phase's widest disjoint wave, first-review passes, fix rounds per closed task, ship review findings, findings left open, and cleanups per part or ship. `--phase <N>` limits it to one phase. Active time leaves out every stretch of 2 minutes or more with no agent working. The count and minutes of the 2 to 15 minute gaps and of the longer gaps print beside it, so a reader can add them back by hand. A minute that two phases share counts half to each. A phase with no marks prints its counts and `n/a` for the times. The ledger held no times, so a run's speed could be read only from one host's session transcripts, which are not split by phase, and a model has no reliable clock.
- 2026-11-11: The agent CLIs follow Omarchy, which installs each one's latest release and updates it every four hours, instead of a mise pin here. CI checks the config against the latest releases. OpenCode 2 ignores V1 plugins and renames the permission actions, so its config moved to the native V2 format. A fake-model run showed OpenCode 2 already covers four of the V1 plugin's five checks. The fifth, a resume under another agent's name, let a planner's session spawn a writer, so a smaller V2 plugin keeps it.
- 2026-11-12: `claude`, `codex`, `opencode`, `gh`, `uv`, and `claude-agent-acp` are pinned in mise here, and `miserc.toml` makes mise skip Omarchy's tool list. This replaces the 2026-11-11 choice to follow Omarchy. The owner wants an agent version to change only on a deliberate bump, and does not use the other agent CLIs that list offered. CI checks the config against the pins.
- 2026-12-09: Codex and OpenCode moved off GPT-6.2 after the Lily POC run repeatedly stopped with work still open. Sol pins moved to GPT-6.1 Sol. `plan` and `advisor` returned to GPT-6 Astra.
- 2026-12-14: OpenCode moved from GPT to the Claude Agent provider, which drives the local Claude Code login, so it matches Claude Code's models. Its role files read `model` and `effort` from the Claude Code agent files, and its five presets follow Claude Code's session tiers. Codex keeps GPT. OpenCode's own tools and permissions still apply, and Claude Code's settings, `CLAUDE.md`, hooks, and MCP servers are not loaded. OpenCode gives a Claude model `edit` and `write` where it gives a GPT model `patch`, so the CI fixture drives those two.

## Validation

`.github/workflows/ci.yml` checks this config on every push to `main` and every pull request. Its step names say what each check covers, and the README's CI section shows how to run them locally.
CI does not cover real model access, MCP authentication, browser operation, terminal notifications, Claude Code's runtime permission decisions, or full-access Codex command execution. Check those on the machine.
