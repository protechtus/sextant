# HOWTO: Sextant Sync (devices and system-to-system sharing)

Status: S1 (framework shipped, real-world loop in validation). Hosting
recipes: HOWTO-self-hosting.md; architecture background: ARCHITECTURE-PUBLIC.md.

Sextant Sync keeps the memory corpus (the markdown files) identical across
your machines, and lets two INDEPENDENT Sextant systems share narrow slices
of context. Derived state (search index, task queue, temporal graph) never
syncs; each machine rebuilds it locally.

## Concepts

- HUB: the install that serves `/sync/v1/*` (your main machine or a VPS).
- DEVICE: your own machine, paired with the hub; sees the whole corpus by
  default (minus secrets and derived dirs), can pull and push.
- PEER: someone else's Sextant system; sees NOTHING except the path
  prefixes you explicitly allowlist; their pushes land in a review inbox,
  never directly in your files.
- Secrets never sync. `.env*`, key material, sqlite files and friends are
  fenced in code (ADR-016 Tier 3); this is not configurable.

## Hub setup

```bash
# 1. Pair a device (LOCAL action on the hub; the token prints ONCE):
sextant-sync pair laptop

# 2. Run the hub (loopback by default; put your ingress in front):
sextant-sync serve                  # 127.0.0.1:8768

# See who is paired and when they last checked in:
sextant-sync devices
sextant-sync revoke laptop          # kill a lost device's access
```

Remote exposure is your ingress choice (in order of recommendation):
Tailscale/WireGuard mesh, Cloudflare tunnel + Access, or a reverse proxy
with HTTPS on a VPS. The hub itself never terminates public traffic.

## Device setup (the spoke)

On Windows (PowerShell) the same two settings are:

```powershell
$env:ATLAS_SYNC_HUB = "https://sync.example.com"          # this window only
$env:ATLAS_SYNC_DEVICE_TOKEN = "paste-token-here"
setx ATLAS_SYNC_HUB "https://sync.example.com"            # every NEW window (not the one you typed it in)
setx ATLAS_SYNC_DEVICE_TOKEN "paste-token-here"
```

`SEXTANT_SYNC_HUB` and `SEXTANT_SYNC_DEVICE_TOKEN` are read the same way. On macOS and Linux:

```bash
# On the device, set (and persist in your shell profile) the hub address
# and the pairing token you were shown:
export ATLAS_SYNC_HUB=https://sync.example.com     # or http://100.x.y.z:8768 on a tailnet
export ATLAS_SYNC_DEVICE_TOKEN=paste-token-here

sextant-sync plan        # what would happen (no changes)
sextant-sync sync        # pull + push; conflicts quarantine for review
sextant-sync checkin     # cheap "am I current?" heartbeat: exit 0 in sync, 1 not current, 2 refused
sextant-sync status      # local corpus, conflicts, inbox
```

With a plain `http://` hub address that is not this machine (a tailnet address included), `status`
prints a warning that the token and your notes travel unencrypted: the tool cannot tell a VPN such
as Tailscale or WireGuard from an open network. On a tailnet the tunnel encrypts the traffic, so the
warning is expected there; anywhere else, put the hub behind a TLS proxy and use its `https://` address.

If the hub stops answering in the middle of a `sync` (it was stopped, or the network dropped), the
client stops at the first failed request, prints one line with what was transferred, what is unknown
(sent but not confirmed: `sextant-sync plan` shows where each file stands) and what was not
transferred, and exits 1. Check that the hub is running and that this machine can reach it, then
run `sextant-sync sync` again: it resumes. On a slow link a request may take long; the client gives
up only when a single read or write waits `ATLAS_SYNC_TIMEOUT` seconds (default 120), and says so.
If the run cannot start at all (the hub is not reachable, is busy, does not answer, or stops in the
middle of its first answer), `sync` prints one line that begins "sync stopped:", changes nothing and
exits 2.

If you ran `sextant-init` on the device, its template `identity/user.md`
differs from the hub's real one, so the very first sync reports a
conflict and parks the hub's copy under `_atlas/sync-conflicts/`. That is
the design working: copy the parked file over the template (or delete the
template before the first sync) and the next sync is clean. A device
initialised by a build older than 2026-11-13 on Windows may report a
conflict on every scaffold file (they were written with CRLF line endings;
the hub's are LF): take the hub's copies the same way, once. Sync compares
bytes, and every build now writes LF on every OS.

The address always starts with `http://` or `https://` (`--hub 127.0.0.1:8768`
is refused with that sentence). The hub accepts at most 20 MB per file and 500
files per request (the client splits a bigger push into requests of 500 and
prints a progress line per request on stderr). A file over 20 MB is not sent:
`plan` lists it as "too large for the hub, not sent" and every `sync` reports it
under `errors` until you split it or move it out of the synced corpus; a hub
older than this build refuses it once and the device does not send the same
bytes again. `plan`, `checkin` and `sync --dry-run` warn when the hub reports an
older state than this device last saw (see "After the hub was restored").

The hub caches its manifest for ten seconds, so `sextant-sync plan` right
after a write on the hub can say "in sync" until the next check.

## Conflict handling

If both sides changed the same file, NOTHING is overwritten: the other
side's copy is parked under `_atlas/sync-conflicts/<date>/...` (the date is
the UTC date) with a
`.meta.json` explaining why, your copy stays live, and `sextant-sync status`
plus `sextant-doctor` show the pending count. The hub parks a copy too when a
push arrives against a file it changed meanwhile (its `status` counts it the
same way, and your side parks the hub's copy in the same sync, so one run
shows both). A device cannot push `_atlas/routing.yaml` or any other file directly under
`_atlas/`: that is the hub's configuration and it flows from the hub to the devices only
(devices pull it like any other file; a push of it is refused by the hub, and the client
prints the refusal under `errors`)
(the hub answers "hub configuration (edit it on the hub)"). Resolving means making your canonical file agree with the other
side, byte for byte (edit it, or copy the parked copy over it); to KEEP both
sides' facts, write the union into your file AND into the hub's live file (a
union on one side alone stays a conflict on every sync, and copying the parked
copy over yours drops your own new facts unless you saved them first). The
parked copy is only a copy. Archive or delete it afterwards so `status` stops counting it; anything
under a subdirectory of `_atlas/` never syncs, so archiving it there is safe.
The `sync` output names the parked path.

Exit codes: a parked conflict is not an error. `sextant-sync plan`, `sync` and `status` exit 0
when a conflict is parked or still pending (`sync` exits 1 when a transfer failed, and 2 when it
could not start: nothing was changed);
`sextant-sync checkin` exits 1 while your corpus and the hub's differ, which includes an
unresolved conflict. A script that must stop on a conflict looks for the `CONFLICT:` lines of
`plan` and `sync`, or the `UNRESOLVED CONFLICTS` line of `status`.

### After the hub was restored from a backup

Restore the hub's corpus AND its state dir together, from the same backup. A corpus restored on its own (over a live
state dir, or by a backup tool that saved only the notes) is caught per file: the hub remembers the last few contents it
held of each file, and a device whose copy is newer than the hub's does not pull it. `plan`, `checkin`, `sync --dry-run`
and `sync` say "the hub holds OLDER copies of N file(s) than this device" and list them (`sync` exits 1); your copies
stay live. Then choose, explicitly:

- `sextant-sync sync --push-newer` on the device with the newest edits puts its copies back on the hub (and a note the
  hub lost in the restore); the other devices are then in sync.
- `sextant-sync sync --pull-older` takes the hub's older copies on this device (yours stay under `versions/`).
- `sextant-sync accept-restore`, ON THE HUB, when the rollback was deliberate: the hub's copies become its newest and
  every device pulls them at its next sync. A note reverted by hand on the hub (an old version copied back) reads as
  older content too; `accept-restore` is the answer there. A revert pushed from a device is a new edit and needs nothing.
  A note the restore REMOVED is not removed from the devices (deletes never sync): they keep it and report it as
  deleted remotely, and `checkin` exits 1, until you remove or archive it on each side.

A device that synced after the backup was taken notices the older hub at its next `sync`: it pulls nothing over your
copies, parks every difference as a conflict, and says "the hub reports an older state than this device last synced (it
was restored from a backup?)". After a restore the PARKED copy is the hub's OLDER one, so do not copy it over your file.
Instead, on the device with the newest edits, check the parked copies against your files (anything only the hub had goes
into your file by hand), then archive the parked folder and run `sync`: your files are pushed and the other devices pull
them. Notes written on the hub itself (its own assistant, `remember`, an editor) count as a change too: a device refuses
a restored hub that lost them, the same way.

## Sharing with another system (federation)

```bash
# Allowlist exactly what they may see (repeatable --prefix):
sextant-sync pair friend --kind peer --prefix reference/sip --scope rw
```

A prefix is a DIRECTORY (`reference/sip/`). A topic written with
`--scope reference:sip` lives in the file `reference/sip.md`, which that
prefix does not cover: share `reference/` or keep shared topics in a folder.

The peer syncs against your hub like a device, but their manifest view is
just the allowlist, and anything they push lands in
`_atlas/sync-inbox/friend/` as a proposal with provenance. Review it and
move what you want into the corpus; nothing under `_atlas/` is indexed,
searched or primed, so a proposal reaches your assistant only after you do.

The allowlist above is the HUB's policy: what the hub shows and accepts.
It cannot decide what the other system is willing to send. The spoke side
of a federation declares its own outbound share, and nothing outside it is
read, serialized or sent (or pulled in):

```bash
# on the peer's machine (repeatable; or ATLAS_SYNC_SHARE=reference/sip/)
sextant-sync sync --hub https://hub.example --token <token> --share reference/sip
```

A peer's pushes are proposals, so a peer is "in sync" when its plan is
clean apart from unchanged proposals; `checkin` and `plan` say how many are
awaiting the hub's review, and an unchanged proposal is never sent twice.
A proposal the peer edited and sent again lands beside the first one as
`<name>_v1.md`; neither replaces the other.

When a hub reports that it pairs you as a peer, or does not say how it
pairs you (a hub older than 2026-11-10), and you have not declared a share,
`sync`, `plan` and `checkin` refuse before anything is read ("declare what
may leave this system"). Syncing with your OWN hub as a device needs no
share: the whole corpus is the point. The hub's own allowlist (its
`--prefix` at pair time) is intersected with your share, so a file the hub
would refuse is never read or sent either.

A conflict stays a conflict until you resolve it: every sync reports it
again and keeps both canonical copies (an identical parked copy is not
parked twice). Resolving means making your canonical file agree with the
hub's (edit it, or copy the parked version over it); the parked copy itself
is only a copy (deleting it clears the count but resolves nothing). The
three-way base for that file advances only once the two sides agree again. If the hub deletes a file
you edited, the sync reports it as deleted remotely and leaves your copy.

## Deletes

Never propagated automatically (archive-not-delete). A file deleted on one
side is REPORTED by `sextant-sync plan` and left alone; deliberate removal is
an operator action on each side.
Until the file is removed (or archived) on every side, the corpora differ, so `sextant-sync checkin`
keeps exiting 1; its line then says that the only differences are ones sync will not act on
("only differences sync will not act on: 1 deleted remotely ..."). A file too large for the hub is
reported the same way.
