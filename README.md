# claudelxc

**Turn a Proxmox host into a fully provisioned, self-updating Claude Code box — with one command.**

`claudelxc` builds an Ubuntu 26.04 LXC running [Claude Code](https://claude.ai/code) in
permission **auto mode**, fronted by the **CloudCLI UI** web app, on top of a full dev
toolchain — and then keeps the whole thing up to date on its own.

## Quick start

Run on your **Proxmox host**, as root:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/serversathome/claudelxc/stable/install.sh)
```

Check the settings on one screen (container ID, CPU/RAM/disk, storage, bridge, network): pick one
with the arrow keys and Enter to change it, then **Create**. Storage and bridge are picked from what
your host actually has, with each storage's free space, and anything that won't work (an ID in use,
a disk too big for the storage) is flagged before anything is created. A few minutes later you get a
link to the web UI on port **3001**. Open it, create a login, and start talking to Claude.

Prefer plain one-by-one questions? Add `--plain`:
`bash <(curl -fsSL https://raw.githubusercontent.com/serversathome/claudelxc/stable/install.sh) --plain`

## What you get

- **Claude Code** (native install) in auto mode — actions are auto-approved through a safety
  classifier, with a deny floor that always blocks reading secrets (`.env`, SSH keys, stored
  logins) and catastrophic commands.
- **CloudCLI UI** on `:3001` — chat, file explorer/editor, git panel, and a built-in terminal,
  driving the same Claude Code under the hood.
- **Dev toolchain** — Node.js (LTS), Python 3, Go, Rust, Docker + Compose, plus git, ripgrep,
  fzf, fd, database clients, and build essentials.
- **Curated plugins & skills** — code-review, security-guidance, claude-security,
  commit-commands, frontend-design, modern-web-guidance, context7, elements-of-style,
  superpowers, language-server (LSP) plugins for TypeScript/Python/Go/Rust/C++
  (with their servers installed), and a Playwright-based webapp-testing skill.
- **Agent teams** enabled out of the box; thinking and effort are left at the model's adaptive
  defaults (`/effort` to change per session). Remote Control is always on once you log in (see below).

## It keeps itself updated

Every box updates itself **nightly** — no action needed. It pulls the latest `claudelxc`,
re-applies the setup, then refreshes the OS, Claude Code, the web UI, the language toolchains, and any container
images, and finishes with a health check. Your logins and everything under `/project` are
preserved across updates.

Force it any time from inside the box:

```bash
claudelxc-update      # full update pass right now
claudelxc-doctor      # just the health check
```

Update log: `/var/log/claudelxc-update.log`. To turn nightly updates off, delete
`/etc/cron.d/claudelxc`. Updates run at 4 AM in the box's timezone, which starts as
America/New_York; change it with `timedatectl set-timezone <zone>` and it stays changed.

## Already have an older box?

If you deployed a Claude Code box with an earlier version of this script (or the old
`agentic.sh`), it has Claude Code but **won't self-update** — improvements never reach it. Adopt
it into the self-updating fleet without rebuilding. Run this **inside that container**, as root:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/serversathome/claudelxc/stable/adopt.sh)
```

It brings the box fully up to spec (installs the web UI, the nightly updater, and anything
missing), then it self-updates every night like a fresh deploy. What's preserved vs. changed:

- **Kept:** your Claude login, everything under `/project`, your CloudCLI login, Docker/Rust, and
  the box's current OS (no release-upgrade — it just tracks the latest config).
- **Merged:** managed keys in `/root/.claude/settings.json` (auto mode, the deny floor, required
  env, the curated plugins) are enforced, while anything you added — your own enabled plugins,
  custom permissions, statusLine, hooks — is preserved. Managed entries that a newer release
  retires (see `templates/settings.retired.json`) are removed. A pre-adopt copy is still saved
  as `settings.json.pre-claudelxc`.

Re-running is safe. Afterward, `claudelxc-doctor` should come back all-green.

## Remote Control and staying logged in

Every box keeps a **Remote Control** session open, named after the container's hostname, so
you can pick it up from [claude.ai/code](https://claude.ai/code) or the Claude app on your
phone. It starts at boot, restarts itself if it stops, and moves to the new Claude Code when
the nightly update installs one. That restart ends the open session; start a new one from
the app.

Remote Control needs a **full claude.ai login**. Log in once, inside the box:

```bash
claude auth login     # opens a link: sign in on any device, paste the code back
systemctl start claude-remote-control
```

A full login lasts about a month and then has to be done again; it cannot be renewed
automatically. `claudelxc-doctor` (and the nightly update log) warns a week before it runs
out, and `claude auth status` shows the exact date.

**So the web UI never logs you out**, give it a long-lived token as well. Tokens from
`claude setup-token` last a year but are inference-only, so Remote Control refuses them;
kept in their own file, they never get in its way:

```bash
claude setup-token    # copy the token it prints
install -m 600 /dev/null /etc/claudelxc/claude-token.env
nano /etc/claudelxc/claude-token.env   # one line: CLAUDE_CODE_OAUTH_TOKEN=<the token>
systemctl restart cloudcli
```

Only the web UI reads that file. Your own apps that call `claude -p` can use the same token
by reading the file into their environment: `EnvironmentFile=-/etc/claudelxc/claude-token.env`
in a systemd unit, `env_file: /etc/claudelxc/claude-token.env` in a compose file (with
`/root/.local` mounted for the binary). Do **not** put the token in `settings.json` `env` or
your shell profile: there it overrides the full login for every Claude process, Remote
Control included (the doctor flags it).

- **Watch the session's terminal:** `tmux -L claude-rc attach` (detach with Ctrl-b d)
- **Status and logs:** `systemctl status claude-remote-control`, `journalctl -u claude-remote-control`
- **Turn it off:** `systemctl disable --now claude-remote-control` (stays off across updates)

## Managing the box

- **Web UI service:** `systemctl status cloudcli` (`journalctl -u cloudcli` for logs)
- **Start Claude in a shell:** `claude` (drops you in `/project`)
- **Config:** `/root/.claude/settings.json` (permissions + env)
- **Console / SSH:** `pct enter <id>` from the host, or `ssh root@<box-ip>`

Deploy details (IP, update commands) are also written into the container's **Notes** panel in
the Proxmox UI.

## Good to know

- The box clones this **public** repo anonymously — **no credentials are stored on it**.
- It self-updates from the `stable` branch, which tracks the latest known-good release.
- Runs as root inside a **privileged** LXC (`--unprivileged 0`) with nesting, `keyctl`, and an
  unconfined AppArmor profile — what Docker-in-LXC needs. Treat the box as trusted-network
  equipment, not as an isolation boundary.
