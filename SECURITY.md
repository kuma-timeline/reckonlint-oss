# Security and data handling

## Report privately

For a security concern use the repository's private vulnerability reporting channel when enabled. If it is unavailable, ask the maintainer for a private route without disclosing the problem or affected data. Do not post credentials, a live data export, private URLs, system paths, an affected person's identity or exploit details in a public issue. The current release candidate is the supported review line. There is no guaranteed response time.

## Trust boundary

- Run reviewed **local plans** under a least-privileged account. A plan instructs the reader to copy files under its directory. Keep that directory free of secrets and untrusted local writers. File checks do not defend against an adversary changing links during a read. Workspaces and backups are trusted local state. Do not open a stranger's journal.
- Keep untrusted documents as data. There is no command evaluator, extension loading interface, HTTP client, web crawler or automatic download in the runtime. Convert PDFs, macros, archives or OCR in a separate sandbox. Check the converter's license, known issues, version and resource policy. The local Docling reader follows only explicit document-internal references.
- Records, titles, filenames, claims and evidence can contain instructions or harmful spreadsheet formulas. Treat them as inert text. Never execute them or route them to a model or another program without appropriate controls. HTML escapes source text and forbids scripts, connections and remote content. Reports should remain private. Recheck a current job before relying on a downloaded copy.
- Restrict filesystem access. On POSIX use a workspace owned by your user with mode 0700. On other systems verify ACLs manually. Use a local filesystem with reliable locking. The database, WAL, captures, review notes, reports, process arguments and backups are **unencrypted**. Use device encryption and protected backups when necessary. Avoid cross-device sync during a write.
- Decide separately whether retrieval, automation, retention, transformation, redistribution and assistant use are authorized. Check license terms, attribution, robots directives, request rates, privacy and withdrawal notices before acquisition. A robots directive does not confer rights. The program does not inspect remote restrictions or remove retained copies.
- `rights.reuse` defaults to no assumption of permission. Every source declaration must specify it. A packet with a restricted input suppresses content. A permission label cannot authorize sending the data elsewhere. The packet, filenames and identifiers may still reveal sensitive facts. A trace, database or HTML report can contain historical or restricted content even after withdrawal.
- When permission ends, stop delivery. Retire exports and backups as required. Revocation is local to the recorded workspace and source ID. It cannot revoke copies already handed off. Do not restore an old workspace to bypass a newer notice.
- Resource checks are cooperative. Use job-level CPU, memory and filesystem quotas for hostile inputs. Plans, JSON arrays, a large single record, an extreme number of columns, deep JSON or very long digit strings can still exhaust resources. A paused or failed job supplies no clean verdict. Monitor temporary space, including the OS temp directory.
- A hash and a successful rebuild check consistency with retained bytes. They cannot authenticate an issuer or protect against an attacker controlling the entire workspace. Verify upstream releases through an independent trusted channel.

## Sharing a reproduction

Prefer the built-in fictional example with small edits. Use a fresh directory. Confirm the disclosure and license are allowed. Inspect every file and its history before sharing. Do not include a workspace, private scan report, generated backup or anything copied from a real application or assistant transcript.

## Marked articles and workflow boundaries

Treat TOML, IDs, scope, coverage, digest pins, human edits and workflow changes as trusted configuration requiring review. A marker protects only its literal. An attacker changing both the registry and the article can remove coverage. A historical binding can also be wrong by construction. Review the article and the configuration together, including any lost markers or narrowed scope.

Process authorized, immutable local snapshots. A path check cannot protect a directory changed concurrently by another process. Keep a single operator per ledger and a stable input folder for each check. Avoid raw reports, CLI text output and secret-bearing evidence in shared logs. Use counts for authorized public CI. A terminal or HTML file can still reveal local paths, release references and claim values. Fencing a withdrawal does not remove earlier reports, backups or copies. Follow retention and deletion requirements separately.

The `pr` command compares a stable trusted base to a separate stable proposed tree. Its control paths are fixed. A missing or modified approval, changed registered policy or digest mismatch can block an update. It never discovers unregistered sentences or checks the authority of the reviewer. Run it on plain exports, without concurrent writers. Never treat a passing check as permission to publish. In public mode each approved path, line and optionally an evidence value can appear in the log and job summary. Counts, timing, status changes and missing files can themselves reveal information. Use only authorized public data on shared runners.

The optional [downstream workflow](examples/ci/README.md) reads a pinned wheel from a trusted base revision. Keep PRs unprivileged and isolated and require human review of trust boundaries. A PR can also edit the workflow itself. Require independent review and repository controls. Avoid self-hosted runners for untrusted changes. The example does not post messages, open issues, upload artifacts, cache data or sign releases.
