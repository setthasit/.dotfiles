# dotfiles

The setup of one [Omarchy](https://omarchy.org) development machine (Arch Linux, Hyprland), managed with [chezmoi](https://chezmoi.io).
It layers personal config on top of what Omarchy ships: the bash additions, Neovim plugins and language extras, Arch packages, language runtimes, and the config of three coding agents: Claude Code, Codex, and OpenCode.
Omarchy keeps the desktop, the terminal, the prompt, and every theme and colour scheme. This repo sets none of them.
No secret, name, email, or home path is committed.

## New machine

Install Omarchy first. Then:

```sh
omarchy pkg add chezmoi
chezmoi init --apply https://github.com/setthasit/.dotfiles.git
cp ~/.bashrc.local.example ~/.bashrc.local && chmod 600 ~/.bashrc.local
$EDITOR ~/.bashrc.local   # fill in the secrets, see Secrets below
exec bash
```

`chezmoi init` asks once for your git name, git email, and work repo directory.
`--apply` writes every managed file, then runs the bootstrap scripts in `home/`, in this order:

1. `run_onchange_after_10-packages.sh.tmpl` installs the packages in `home/.chezmoidata/packages.toml` with `omarchy pkg add` and `omarchy pkg aur add`. Both skip what is installed and never upgrade. It asks for your sudo password.
2. `run_onchange_after_20-mise-install.sh.tmpl` installs every pin in the mise config.
3. `run_onchange_after_30-herdr-integrations.sh.tmpl` installs herdr's agent-state hooks for Claude Code and Codex, and herdr's bash completion.
4. `run_onchange_after_40-claude-mcp.sh.tmpl` registers the shared MCP (Model Context Protocol) servers with Claude Code.

chezmoi runs a script again when its rendered text changes.
Script 10 embeds a hash of the package list, script 20 a hash of the mise config, script 30 the installed herdr version, and script 40 the `claude` path and the server list.
After `omarchy update` moves herdr, run `chezmoi apply` so script 30 regenerates the hooks for the new version.

The clone uses HTTPS because the new machine has no SSH key yet.
To push from it later, run `chezmoi cd`, then `git remote set-url origin git@github.com:setthasit/.dotfiles.git`.

## Daily use

| Task | Command |
|---|---|
| Edit a managed file | `chezmoi edit ~/.bashrc`, then `chezmoi apply` |
| Adopt a file changed in place | `chezmoi add ~/.bashrc` |
| Adopt a change to a file rendered from a `.tmpl` source | `chezmoi diff <file>`, then merge it into the source by hand |
| Delete a managed file | Delete it from `home/` and add its target path to `home/.chezmoiremove`. `chezmoi apply` never removes a file that only vanished from the source |
| See local drift | `chezmoi status` or `chezmoi diff` |
| Pull changes from another machine | `chezmoi update` |
| Add an Arch package | Add it to `pacman` or `aur` in `home/.chezmoidata/packages.toml`, then `chezmoi apply` |
| Pin a CLI with mise | `mise use -g <tool>@<version>`, then `chezmoi add ~/.config/mise/config.toml` |
| Remove a package | Delete its line, then `sudo pacman -Rs <package>`. Nothing removes it for you |
| Upgrade the system | `omarchy update`. Bump a mise pin by hand |

## Layout

| Path | Holds |
|---|---|
| `home/` | The chezmoi source. `.chezmoiroot` points chezmoi here. Every path in this README is relative to the repo root |
| `home/.chezmoidata/` | Data the templates read: Arch packages, agent roles, MCP servers, denied commands, secret paths, protected agent config |
| `home/.chezmoitemplates/` | Template fragments that several files include |
| `home/dot_bashrc` | Omarchy's `~/.bashrc`, plus this repo's additions |
| `home/dot_config/ai/AGENTS.md.tmpl` | The agent policy that all three agent hosts load |
| `home/dot_claude/`, `home/private_dot_codex/`, `home/dot_config/opencode/` | Config for Claude Code, Codex, and OpenCode |
| `home/dot_claude/mods/plan-band/` | A Claude Code mod that shows the state of a checkbox plan run above the prompt |
| `home/dot_claude/mods/meter/` | A Claude Code mod that shows cost per agent role, tool timing, context use, and guard blocks |
| `home/dot_agents/skills/` | The agent skills, rendered to `~/.agents/skills/` |
| `home/run_onchange_after_*.sh.tmpl` | The four bootstrap scripts |
| `docs/agent-configuration.md` | How the agent config fits together, and how to change it |
| `.github/` | The CI (continuous integration) workflow, its check scripts, and the chezmoi data CI renders with |
| `tests/` | Unit tests for the plan checker, the skill checker, the image script, and the Claude MCP script |

## On top of Omarchy

Omarchy owns a file unless this repo manages it. chezmoi never touches a file it does not manage.

| Area | Omarchy owns | This repo adds |
|---|---|---|
| Shell | bash, starship, zoxide, fzf, its aliases and functions in `/usr/share/omarchy/default/bash/` | `~/.bashrc`: the Omarchy skeleton, `~/.bashrc.local` for secrets, and the Android, gcloud, and JetBrains paths |
| Terminal | foot, Ghostty, Kitty, or Alacritty config, fonts, and colours | Nothing |
| Themes | Every colour scheme, through `omarchy theme set` | Nothing. Claude Code uses the `custom:omarchy` theme, OpenCode keeps Omarchy's `system` theme, and the status line uses terminal palette slots |
| Neovim | The LazyVim starter, `lua/plugins/theme.lua` (the active theme), theme hot reload, transparency, `config/remote_clipboard.lua` | Language extras in `lazyvim.json`, `codecompanion.nvim`, `d2`, `denols`, the Go test adapter, `options.lua` with relative numbers and autoformat on |
| herdr | The package and `~/.config/herdr/config.toml`: keys, theme, and layout | The agent-state hooks for Claude Code and Codex, and bash completion, from script 30 |
| Agent CLIs | The account switcher | `claude`, `codex`, and `opencode` pinned through mise, and their config: roles, permissions, MCP servers, and skills |
| Agent skills | `omarchy`, `omarchy-app`, and `diagnose-crash`, linked into `~/.claude/skills`, `~/.agents/skills`, and `~/.codex/skills` | The shared skills in `home/dot_agents/skills/`. `chezmoi apply` leaves Omarchy's links in place, and `.chezmoiignore` keeps them out of the repo |
| Git | `~/.config/git/config`: aliases, rebase on pull, histogram diffs | `~/.gitconfig`: identity, the work include, and GitLab over SSH. `~/.gitconfig` wins where both set a key |

`options.lua` replaces Omarchy's. It keeps Omarchy's clipboard bridge and turns relative line numbers and autoformat on, which Omarchy turns off.
OpenCode's `cli.json` stays Omarchy's. `modify_cli.json` merges in only the notification settings.

## Packages: pacman, AUR, and mise

- pacman owns system packages and every CLI that tracks one version. The official repos come first. A tool that is only in the AUR goes in the `aur` list.
- mise owns language runtimes and every CLI whose version a project or CI has to match. A tool moves to mise when a repo needs to pin it.
- A tool with no aarch64 Arch package comes from mise, so it installs from a prebuilt binary: `shellcheck`, `golang-migrate`, `http-server`, and `sentry-wizard`.
- Nothing in `packages.toml` repeats what Omarchy installs. Its header lists those. Omarchy's own lists are `/usr/share/omarchy/install/*.packages`.
- `claude`, `codex`, `opencode`, `gh`, and `uv` are pinned in `home/dot_config/mise/config.toml`. `home/dot_config/mise/miserc.toml` makes mise skip Omarchy's `/etc/mise/conf.d/omarchy-tools.toml`, which would install them and `node` at `latest`, update the agents every four hours, and offer 25 more tools on first use, 19 of them agent CLIs. `omarchy-mise-default-tools enable` brings that list back until the next `chezmoi apply`. The agents' own updaters stay off so only a pin moves them: `DISABLE_AUTOUPDATER` in Claude Code's `settings.json`, `check_for_update_on_startup = false` for Codex, and `"update": "disable"` for OpenCode.
- Omarchy's `mup` alias upgrades every mise tool that is not pinned. It never moves a pin.
- Neovim, herdr, ruby, and lua come from Omarchy's packages. Never run `herdr update`. Let `omarchy update` move it.
- Two runtimes overlap with Omarchy on purpose. The `python` and `ruby` pins sit beside pacman's `python` 3.14 and `ruby` 3.4, which Omarchy's own tools need, and win in an interactive shell because `mise activate` puts them first. Drop a pin to use Omarchy's version instead.
- A project pins its own versions in its `.mise.toml`. `.nvmrc` files are honoured.

`watchman` and `tinkey` from the old macOS setup are left out: neither has an aarch64 Arch package or a mise backend.

## Neovim

`nvim` is LazyVim. Omarchy sets the colorscheme and reloads it when `omarchy theme set` runs.

- Its LazyVim extras are nvim-cmp, yanky, prettier, the test core, dot, mini-hipatterns, and the astro, cmake, docker, dotnet, elixir, git, go, helm, java, json, kotlin, markdown, python, sql, svelte, tailwind, toml, and yaml language extras.
- `codecompanion.nvim` chats with Claude Code through `claude-agent-acp`, pinned in mise beside `claude`. `<leader>aa` toggles the chat.
- `lazyvim.json` and `lazy-lock.json` are managed. LazyVim rewrites them when you toggle an extra or update a plugin, and the Omarchy theme plugins join the lock on first start. `chezmoi diff` shows that change until you run `chezmoi re-add`.

## Agents

One policy file, `home/dot_config/ai/AGENTS.md.tmpl`, reaches Claude Code, Codex, and OpenCode.
To change a rule, edit that file, then run `chezmoi apply`.
Roles, models, permissions, MCP servers, and every other change are in [docs/agent-configuration.md](docs/agent-configuration.md).

OpenCode runs version 2, and its config uses OpenCode 2's native format. A small plugin, `home/dot_config/opencode/plugins/subagent-guard/`, closes the one gap OpenCode 2 leaves in subagent authorization. See the OpenCode section of the agent docs.

## Deliberately not managed

chezmoi manages only what is under `home/`. These paths stay on the machine and out of the repo.
`chezmoi add` skips a path that `home/.chezmoiignore` lists.

| Path | Why | In `.chezmoiignore` |
|---|---|---|
| `~/.config/gh` | GitHub account identity and OAuth state | yes |
| `~/.config/k9s` | Cluster and context names | yes |
| `~/.gitconfig.work` | Work git identity for repos under the work directory | yes |
| `~/.agents/skills/backend-architecture` | A work-specific skill. Copy it by hand from a private source | yes |
| `~/.claude.json` | Claude Code account, project history, and user-scope MCP servers | yes |
| `~/.claude/themes` | Written by `omarchy theme set` | yes |
| Omarchy's skill links in `~/.claude/skills` and `~/.agents/skills` | Owned by the omarchy package | yes |
| Codex state in `~/.codex`: auth, sessions, history, herdr's `hooks.json` and `hooks/`, `rules/default.rules`, Omarchy's `skills/` | Machine-local, often holds credentials | yes, everything except the managed files |
| OpenCode state: `~/.local/share/opencode`, `~/.local/state/opencode`, `~/.cache/opencode` | Machine-local, holds credentials | yes |
| OpenCode's `cli.json`, apart from `attention` | The terminal client and Omarchy write it | no, a `modify_` script merges one key |
| Claude Code state in `~/.claude`: sessions, history, caches, herdr's `hooks/herdr-agent-state.sh` | Machine-local | no |
| Everything else Omarchy writes to `~/.config`: `hypr`, `omarchy`, `herdr`, terminals, `starship.toml`, `git/config` | Omarchy's | no |

herdr writes its own hook files to match the installed herdr version. Claude Code's `SessionStart` hook entry is managed in `settings.json`.

## Secrets

No credential is committed. `~/.bashrc.local` exports them. It is unmanaged, mode 600, and `.bashrc` sources it last. Every consumer names the variable and never stores its value:

| Variable | Read by |
|---|---|
| `EXPO_TOKEN`, `CONTEXT7_TOKEN` | MCP bearer tokens. Claude Code stores `${EXPO_TOKEN}` literally in `~/.claude.json`. Codex names the variable in `bearer_token_env_var`. OpenCode uses `{env:EXPO_TOKEN}` in a header |
| `OPENAI_API_KEY` | The `image-generation` skill script, at run time |
| `TYPESAFE_API_KEY` | Nothing in this repo. It is listed in `home/dot_bashrc.local.example` only |

`.bashrc` sources the file only in an interactive shell, so an agent started from Omarchy's launcher in a terminal sees the tokens.
Notion uses OAuth and needs no variable. Check a file for literal secrets before you `chezmoi add` it.

## Identity and absolute paths

No name, email, hostname, or home path is committed.
`home/.chezmoi.toml.tmpl` asks for the git identity and the work repo directory once and stores them in `~/.config/chezmoi/chezmoi.toml`.
`home/dot_gitconfig.tmpl` renders them into `~/.gitconfig`. Repos under the work directory take their identity from `~/.gitconfig.work`. An empty work directory leaves that include out.
When a pull adds a new prompt, `chezmoi apply` fails until `chezmoi init` asks for it.
A file that needs a home path uses `{{ .chezmoi.homeDir }}` in a `.tmpl` source.

## CI

`.github/workflows/ci.yml` runs on every push to `main` and every pull request, on an Ubuntu runner with mise. Each step's `name` says what it checks.
It installs the `claude`, `codex`, and `opencode` versions pinned in `home/dot_config/mise/config.toml`. The OpenCode check drives OpenCode 2 against a local fake model to test delegation, resumes, and file permissions.
gitleaks only detects a secret after the push. Turn on GitHub push protection to block one before it lands.

From the repo root, with the mise pins on `PATH`:

```sh
gitleaks git . --redact --no-banner
./.github/scripts/check-identity-leak.sh
./.github/scripts/check-claude-skill-links.sh
./.github/scripts/check-em-dash.sh
./.github/scripts/check-statusline.sh
python3 .github/scripts/check-codex.py
python3 .github/scripts/check-opencode.py
python3 -m unittest discover -s tests -v
shellcheck --shell=bash --exclude=SC1091 home/dot_bashrc home/dot_bashrc.local.example
shellcheck home/dot_config/opencode/modify_cli.json
```

The other checks read a rendered home directory. This renders one into a temp directory the way CI does:

```sh
ci=$(mktemp -d)
python3 .github/scripts/render-home.py "$ci/home"
python3 .github/scripts/check-approvals.py "$ci/home"
python3 .github/scripts/check-claude.py "$ci/home"
python3 "$ci/home/.agents/skills/writing-for-agents/scripts/check_skills.py"
python3 "$ci/home/.agents/skills/implementation-plan-creator/scripts/plan_check.py" --help > /dev/null
claude plugin test "$ci/home/.claude/mods/plan-band"
claude plugin test "$ci/home/.claude/mods/meter"
rm -rf "$ci"
```
