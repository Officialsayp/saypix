# Verified direct-origin deployment

This procedure replaces the historical inline tar extraction in
`.github/workflows/deploy-direct-origin.yml`. It does not install Nginx,
change DNS/TLS, create a privileged account, or modify retention.

The deploy workflow builds once in its verify job, runs npm/static and
isolated Nginx checks on that output, checks tracked dist, and packages
the verified files. A manifest records commit, run, attempt and each
file SHA-256. The deployment job downloads the exact immutable GitHub
artifact ID from that job and checks the archive SHA-256, provenance and
manifest locally and on the server. Artifact retention is seven days.
SHA-256 establishes integrity relative to trusted CI output, not a
cryptographic signature or independent attestation.

The four existing required check names are unchanged. Only the deploy
job uses the production concurrency group; it runs for enabled pushes
to main, not PRs or manual dispatch. The runner checks main's current
tip immediately before SSH; a stale queued/retried job fails closed.
A newer merge can occur during an in-flight publish: the serialized
new deployment must then run normally. Do not bypass these controls
by starting old workflow revisions manually.

The SSH step uses the existing non-root deploy account and pinned
known_hosts with strict host-key checking. It streams the bounded
archive without a shared /tmp upload filename. The server validates
the archive and writes a private temporary directory on the release
filesystem, then renames it to the existing SHA-based layout. An
existing SHA is never overwritten; only an exact matching file tree
can be reused. No release deletion is performed by deployment.

The shared persistent deployment lock is held from before release
inspection until local TLS smoke/rollback finishes. It is the same
inode used by the existing root-owned release-prune script. Current
must already point at a safe SHA directory: first-install recovery
is a separate procedure. Both content hosts are tested through
loopback with real TLS SNI and certificate verification, including
response bytes, assets, Markdown, headers, discovery, language
redirects and the www redirect. Release identity is the current
SHA pointer plus the exact response bytes; there is no new web
endpoint or exposed internal manifest. The prior release is checked
against its own files, allowing legacy releases without Markdown.
Public smoke runs separately after the committed local transaction;
an external network failure does not roll back an otherwise
verified local release.

## Interruption and rollback

Before switching current, the transaction creates the visible symlink
rollback-pending to the previous release. The existing prune script
protects site-level symlink targets. SIGTERM, SIGINT, SIGHUP and local
smoke failure trigger atomic restoration and verification of the
previous release. A failed rollback is reported explicitly and retains
the marker. SIGKILL, power loss or a crash cannot be caught in-process;
the marker blocks subsequent deployment and protects the rollback
target from ordinary pruning. This is not a guarantee of zero downtime
or crash-durable fsync across a power failure.

If the marker exists, stop publication. Under the existing shared
deployment lock, inspect current and rollback-pending, verify the
recorded previous release and actual TLS responses, then restore
current atomically if needed. Remove only the marker after confirming
the selected release is healthy. Do not remove the lock inode, delete
either release, or infer success from a symlink alone. Use the existing
[recovery runbook](recovery-runbook.md) for owner-authorized recovery.

The active root still serves only its own fingerprinted assets.
Clients with older HTML can request an old asset after a switch. The
transaction reports previous asset paths missing in the new release;
it does not weaken immutable caching or copy unverified historic assets
into the candidate. A cross-release asset-serving design is separate
work, requiring cache and routing tests.

## Verification

Run the standard npm tests and the isolated transaction suite:

    npm ci
    npm test
    python3 -B scripts/test_release.py
    npm run check:nginx

The tests use temporary directories, not the production root, and
exercise real filesystem operations and flock. Smoke failure injection
does not publish a faulty site. Isolated Nginx tests exercise the
HTTP profile; production TLS and workflow/SSH integration require a
controlled real deployment. Review CI and the current live release
before merging: a merge into main can deploy production.
