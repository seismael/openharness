# Installation

OpenHarness is designed first as **5 native skills and specialized subagents** that install directly into your AI coding tool (`agy`, `opencode`, `claude`, `codex`, `gemini`). It also ships a zero-dependency deterministic CLI package and GitHub Action for CI harness verification.

---

## 1. Native Skill Installation (Recommended)

Install all 5 bundled skills (`loop`, `audit`, `characterize`, `enhance`, `knowledge`) directly into your host environment in a single command using the included installer:

```sh
# Antigravity CLI (~/.gemini/antigravity-cli/skills/)
python tools/install_skill.py --all --host agy

# OpenCode (~/.config/opencode/skills/)
python tools/install_skill.py --all --host opencode

# Claude Code (~/.claude/skills/)
python tools/install_skill.py --all --host claude

# Codex CLI (~/.agents/skills/)
python tools/install_skill.py --all --host codex

# Gemini CLI (~/.gemini/skills/)
python tools/install_skill.py --all --host gemini

# Antigravity IDE (~/.gemini/config/skills/)
python tools/install_skill.py --all --host agy-ide
```

### Project-Scoped Installation

To install the skills locally into the current repository's `.agents/skills/` (shared across compatible tools) or host-specific project directory:

```sh
python tools/install_skill.py --all --host agy --scope project
```

### Installing a Single Skill

You can also install a single skill by name:

```sh
python tools/install_skill.py --skill loop --host agy
python tools/install_skill.py --skill audit --host claude
```

Or copy to an exact manual destination path:

```sh
python tools/install_skill.py --skill characterize --to ~/.claude/skills/characterize
```

Use `--check` to dry-run any installation without writing files.

---

## Native Vendor Locations

| Host | User / Global Skill Directory | Project Skill Directory | Native Invocation |
| :--- | :--- | :--- | :--- |
| **Antigravity CLI (`agy`)** | `~/.gemini/antigravity-cli/skills/<skill>/` | `.agents/skills/<skill>/` | `/<skill>` in TUI or explicit name |
| **OpenCode** | `~/.config/opencode/skills/<skill>/` | `.opencode/skills/<skill>/` | Native skill interface or prompt |
| **Claude Code CLI** | `~/.claude/skills/<skill>/` | `.claude/skills/<skill>/` | `/<skill>` |
| **Codex CLI** | `~/.agents/skills/<skill>/` | `.agents/skills/<skill>/` | `$<skill>`, or select in `/skills` |
| **Gemini CLI** | `~/.gemini/skills/<skill>/` | `.gemini/skills/<skill>/` | `/skills list` or explicit name |
| **Antigravity IDE** | `~/.gemini/config/skills/<skill>/` | `.agents/skills/<skill>/` | Name skill in prompt |

---

## 2. Optional Standalone CLI & GitHub Action (For CI)

For pull-request verification, lockfile enforcement, and automated CI gating, OpenHarness is available as a standard Python package and GitHub Action:

```sh
pipx install openharness       # isolated, recommended
# or
python -m pip install openharness
```

From source for development:

```sh
python -m pip install -e ".[dev]"
openharness --version
```

### GitHub Actions Workflow

```yaml
- uses: seismael/openharness@v0.2.0
  with:
    manifest: harness.json
    requirements: requirements.json
    lock: harness.lock
```

The action writes a report, gates on audit findings, inventory gaps, and drift, and can maintain an updated pull-request comment.

---

## Confirming Discovery

1. **Verify Skill Loading**: Ask your AI assistant to list or load the installed skill (e.g. `/<skill>` or `/skills`).
2. **First Run**:
   - `/characterize`: Tailor configuration from user goals and repository structure.
   - `/knowledge`: Initialize or update `.agents/knowledge/` MOC wiki.
   - `/audit`: Run an audit on the current workspace or a remote repository URL.
   - `/loop "<target>"`: Run an autonomous optimization loop against a declarative objective.
   - `/enhance`: Review and optimize your active agent configuration based on session transcripts.
