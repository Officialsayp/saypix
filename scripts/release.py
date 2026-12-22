#!/usr/bin/env python3
"""Package verified dist and publish it via a non-root, locked release transaction."""
import contextlib
import fcntl
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path("/var/www/maxzolotoy")
LOCK = ".deploy-maxzolotoy.lock"
PENDING = "rollback-pending"
SHA = re.compile(r"[a-f0-9]{40}")
DIGEST = re.compile(r"[a-f0-9]{64}")
NUMBER = re.compile(r"[1-9][0-9]{0,19}")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
MAX_ARCHIVE = 8 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_FILES = 256
ROOT_FILES = {
    "ru/index.html", "en/index.html", "ru/index.md", "en/index.md",
    "llms.txt", "robots.txt", "sitemap.xml", "favicon.svg", "favicon.ico",
    "favicon.png", "apple-touch-icon.png", "og-ru.png", "og-en.png",
    "_headers", "_redirects",
}
HIDDEN_HTTP = {"_headers", "_redirects"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    parts = name.split("/")
    return len(name) <= 200 and all(PART.fullmatch(p) for p in parts)


def provenance(commit, run, attempt):
    require(SHA.fullmatch(commit) and NUMBER.fullmatch(run) and NUMBER.fullmatch(attempt),
            "Invalid artifact provenance")
    return {"commit": commit, "run": run, "attempt": attempt}


def validate_layout(files, legacy=False):
    require({"ru/index.html", "en/index.html"} <= files.keys(), "Missing language documents")
    if not legacy:
        require(ROOT_FILES <= files.keys(), "Missing required build outputs")
        require(all(n in ROOT_FILES or re.fullmatch(r"assets/[A-Za-z0-9_][A-Za-z0-9._-]*", n)
                    for n in files), "Unexpected build output")
    for lang in ("ru", "en"):
        html = files[f"{lang}/index.html"].decode("utf-8")
        assets = {x.split("#", 1)[0].lstrip("/") for x in re.findall(
            r'(?:href|src|data-curtain-fragment)="(/assets/[^"]+)"', html)}
        require(assets and assets <= files.keys(), f"Missing referenced {lang} asset")
        if not legacy:
            url = f"https://maxzolotoy.com/{lang}/index.md"
            require(f'<html lang="{lang}"' in html and f'<main id="main-{lang}">' in html,
                    f"Invalid {lang} HTML")
            require(f'rel="alternate" type="text/markdown" href="{url}"' in html,
                    "Missing Markdown discovery")
            require(url.encode() in files["llms.txt"], "Missing llms discovery")
            require(files[f"{lang}/index.md"].startswith(b"# "), "Invalid Markdown")


def owned(path, kind, uid):
    s = path.lstat()
    require(kind(s.st_mode) and s.st_uid == uid and not s.st_mode & 0o022,
            "Unsafe file type, owner or permissions: " + path.name)
    if kind is stat.S_ISREG:
        require(s.st_nlink == 1, "Hardlinked file: " + path.name)
    return s


def tree_files(root, uid):
    owned(root, stat.S_ISDIR, uid)
    require(root.resolve(strict=True) == root.absolute(), "Symlinked release path")
    files, total = {}, 0
    for directory, dirs, names in os.walk(root, followlinks=False):
        for name in dirs:
            p = Path(directory) / name
            owned(p, stat.S_ISDIR, uid)
            require(safe_name(p.relative_to(root).as_posix()), "Unsafe directory path")
        for name in names:
            p = Path(directory) / name
            s = owned(p, stat.S_ISREG, uid)
            key = p.relative_to(root).as_posix()
            require(safe_name(key), "Unsafe file path")
            total += s.st_size
            require(total <= MAX_TOTAL and len(files) < MAX_FILES, "Release exceeds limits")
            files[key] = p.read_bytes()
    return files


def package(dist, archive, meta):
    files = tree_files(dist.absolute(), os.getuid())
    validate_layout(files)
    manifest = json.dumps({"schema": 1, **meta, "files": {
        name: digest(data) for name, data in sorted(files.items())
    }}, sort_keys=True, separators=(",", ":")).encode()
    with tarfile.open(archive, "w:gz", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in [("manifest.json", manifest), *(
                ("site/" + n, d) for n, d in sorted(files.items()))]:
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o644
            tar.addfile(member, io.BytesIO(data))
    raw = archive.read_bytes()
    require(len(raw) <= MAX_ARCHIVE, "Compressed archive exceeds limit")
    require(decode_archive(raw, digest(raw), meta) == files, "Packaging round-trip mismatch")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate manifest key")
        result[key] = value
    return result


def decode_archive(raw, expected_sha, meta):
    require(DIGEST.fullmatch(expected_sha) and 0 < len(raw) <= MAX_ARCHIVE,
            "Invalid archive size or SHA-256")
    require(digest(raw) == expected_sha, "Archive SHA-256 mismatch")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        expanded = stream.read(MAX_TOTAL + 1024 * 1024 + 1)
    require(len(expanded) <= MAX_TOTAL + 1024 * 1024, "Expanded archive exceeds limit")
    entries, total = {}, 0
    with tarfile.open(fileobj=io.BytesIO(expanded), mode="r:") as tar:
        for member in tar:
            name = member.name
            require(safe_name(name) and (name == "manifest.json" or name.startswith("site/")),
                    "Unsafe archive member path")
            require(member.type == tarfile.REGTYPE and not member.pax_headers
                    and member.mode == 0o644, "Only plain regular files are accepted")
            require(name not in entries and len(entries) < MAX_FILES + 1,
                    "Duplicate or excessive archive members")
            total += member.size
            require(0 <= member.size and total <= MAX_TOTAL, "Archive contents exceed limit")
            entries[name] = tar.extractfile(member).read()
    require("manifest.json" in entries, "Missing manifest")
    manifest = json.loads(entries.pop("manifest.json"), object_pairs_hook=unique_keys)
    files = {name.removeprefix("site/"): data for name, data in entries.items()}
    expected = {"schema": 1, **meta, "files": {
        name: digest(data) for name, data in files.items()
    }}
    require(manifest == expected, "Manifest, provenance or file digest mismatch")
    validate_layout(files)
    return files


def layout(base):
    uid = os.getuid()
    for path in (base, base / "releases"):
        owned(path, stat.S_ISDIR, uid)
        require(path.resolve(strict=True) == path.absolute(), "Symlinked deployment directory")
    return base / "releases"


def active(base, releases):
    pointer = base / "current"
    require(pointer.is_symlink() and pointer.lstat().st_uid == os.getuid(),
            "No safe previous current; bootstrap is a separate operation")
    target = pointer.resolve(strict=True)
    require(target.parent == releases and SHA.fullmatch(target.name),
            "Current points outside the SHA release layout")
    owned(target, stat.S_ISDIR, os.getuid())
    return target


@contextlib.contextmanager
def deployment_lock(base, timeout=120):
    releases = layout(base)
    path = releases / LOCK
    before = owned(path, stat.S_ISREG, os.getuid())
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
    try:
        s = os.fstat(fd)
        require((s.st_dev, s.st_ino) == (before.st_dev, before.st_ino), "Lock inode changed")
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, "Deployment lock timeout")
                time.sleep(0.1)
        after = path.lstat()
        require((s.st_dev, s.st_ino) == (after.st_dev, after.st_ino), "Lock inode replaced")
        yield releases
    finally:
        os.close(fd)


def materialize(releases, commit, files):
    target = releases / commit
    if os.path.lexists(target):
        require(tree_files(target, os.getuid()) == files, "Existing SHA release differs; refusing overwrite")
        return target
    with tempfile.TemporaryDirectory(prefix=".incoming-", dir=releases) as work:
        candidate = Path(work) / "site"
        candidate.mkdir(mode=0o755)
        for name, data in files.items():
            p = candidate / name
            p.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            with p.open("xb") as stream:
                stream.write(data)
            p.chmod(0o644)
        require(tree_files(candidate, os.getuid()) == files, "Extracted files differ")
        require(not os.path.lexists(target), "Release appeared during extraction")
        os.rename(candidate, target)
    return target


def switch(base, target):
    require(target.parent == base / "releases" and SHA.fullmatch(target.name),
            "Unsafe switch target")
    owned(target, stat.S_ISDIR, os.getuid())
    with tempfile.TemporaryDirectory(prefix=".switch-", dir=base) as work:
        pointer = Path(work) / "next"
        pointer.symlink_to(target)
        os.replace(pointer, base / "current")


def interruption(signum, _frame):
    raise InterruptedError(f"Signal {signum}")


@contextlib.contextmanager
def signals(handler):
    watched = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
    previous = {sig: signal.signal(sig, handler) for sig in watched}
    try:
        yield
    finally:
        for sig, old in previous.items():
            signal.signal(sig, old)


def http(host, path, deadline, method="GET", language=None):
    remaining = deadline - time.monotonic()
    require(remaining > 0, "Smoke deadline exceeded")
    cmd = ["curl", "--disable", "--silent", "--show-error", "--http1.1",
           "--noproxy", "*", "--resolve", f"{host}:443:127.0.0.1",
           "--connect-timeout", "3", "--max-time", str(min(remaining, 6)),
           "--max-filesize", str(MAX_TOTAL), "--header", "Accept-Encoding: identity",
           "--include"]
    if method == "HEAD":
        cmd.append("--head")
    if language:
        cmd.extend(["--header", "Accept-Language: " + language])
    response = subprocess.run(cmd + [f"https://{host}{path}"], check=True,
                              capture_output=True, timeout=min(remaining + 1, 7)).stdout
    head, sep, body = response.partition(b"\r\n\r\n")
    require(sep, "Malformed HTTP response")
    status_line, *lines = head.decode("iso-8859-1").split("\r\n")
    headers = {}
    for line in lines:
        key, value = line.split(":", 1)
        headers.setdefault(key.lower(), []).append(value.strip())
    return int(status_line.split()[1]), headers, body


def smoke(target, files, legacy=False, request=http):
    validate_layout(files, legacy=legacy)
    deadline = time.monotonic() + 90

    def probe(host, path, status, expected=None, method="GET", language=None, location=None):
        code, headers, body = request(host, path, deadline, method, language)
        label = f"{host}{path} {method}"
        require(code == status, label + ": unexpected status")
        if expected is not None:
            require(body == expected, label + ": response bytes differ")
        if location:
            require(headers.get("location") == [location], label + ": wrong redirect")
        return headers

    def header(headers, name, value):
        require(headers.get(name, []) == [value], "Wrong/missing/duplicate " + name)

    for host in ("maxzolotoy.com", "origin.maxzolotoy.com"):
        def policy(h, path):
            for name, value in (
                ("x-content-type-options", "nosniff"), ("x-frame-options", "DENY"),
                ("referrer-policy", "strict-origin-when-cross-origin"),
                ("permissions-policy", "camera=(), microphone=(), geolocation=()"),
                ("cache-control", "public, max-age=31536000, immutable" if path.startswith("/assets/")
                 else "public, max-age=0, must-revalidate"),
            ):
                header(h, name, value)
            if host.startswith("origin."):
                header(h, "x-robots-tag", "noindex, nofollow")
            else:
                require("x-robots-tag" not in h, "Unexpected apex noindex")
        probe(host, "/_health", 200, b"ok\\n")
        for lang in ("ru", "en"):
            h = probe(host, f"/{lang}/", 200, files[f"{lang}/index.html"])
            policy(h, f"/{lang}/")
            require(h.get("content-type", [""])[0].startswith("text/html"), "HTML MIME")
            probe(host, "/?b2=1", 302, language=lang, location=f"/{lang}/?b2=1")
            probe(host, f"/{lang}?b2=1", 308, location=f"/{lang}/?b2=1")
            name = f"{lang}/index.md"
            if name in files:
                for method in ("GET", "HEAD"):
                    h = probe(host, "/" + name, 200,
                              files[name] if method == "GET" else b"", method)
                    policy(h, "/" + name)
                    header(h, "content-type", "text/markdown; charset=utf-8")
                    header(h, "link", f'<https://maxzolotoy.com/{lang}/>; rel="canonical"')
        for name, data in sorted(files.items()):
            if name in HIDDEN_HTTP or name in {"ru/index.html", "en/index.html", "ru/index.md", "en/index.md"}:
                continue
            if legacy and not (name in ROOT_FILES or name.startswith("assets/")):
                continue
            h = probe(host, "/" + name, 200, data)
            policy(h, "/" + name)
            if name == "llms.txt":
                require(h.get("content-type", [""])[0].startswith("text/plain"), "llms MIME")
    probe("www.maxzolotoy.com", "/en/?b2=1", 308,
          location="https://maxzolotoy.com/en/?b2=1")
    print("Local TLS/HTTP byte smoke passed:", target.name, flush=True)


def apply_release(base, raw, expected_sha, meta, smoke_fn=smoke, lock_timeout=120):
    files = decode_archive(raw, expected_sha, meta)
    with signals(interruption), deployment_lock(base, lock_timeout) as releases:
        pending = base / PENDING
        require(not os.path.lexists(pending), "Unresolved prior transaction; inspect rollback-pending")
        previous = active(base, releases)
        old_files = tree_files(previous, os.getuid())
        validate_layout(old_files, legacy=True)
        target = materialize(releases, meta["commit"], files)
        if previous == target:
            smoke_fn(target, files, False)
            print("Verified idempotent deployment:", target.name, flush=True)
            return
        missing = {n for n in old_files if n.startswith("assets/")} - files.keys()
        if missing:
            print("NOTICE: previous immutable asset paths absent in candidate:", len(missing), flush=True)
        smoke_fn(previous, old_files, True)
        try:
            # Visible pointer: the existing prune script protects all site/* symlinks.
            # If SIGKILL/power loss prevents rollback, this also blocks later deploys.
            pending.symlink_to(previous)
            switch(base, target)
            smoke_fn(target, files, False)
            require(active(base, releases) == target, "Current changed during transaction")
            pending.unlink()
        except BaseException as original:
            if os.path.lexists(pending):
                with signals(signal.SIG_IGN):
                    try:
                        require(pending.is_symlink() and pending.resolve(strict=True) == previous,
                                "Rollback pointer changed")
                        switch(base, previous)
                        smoke_fn(previous, old_files, True)
                        pending.unlink()
                        print("ROLLBACK VERIFIED:", previous.name, flush=True)
                    except BaseException as rollback_error:
                        raise RuntimeError("ROLLBACK FAILED; keep rollback-pending and inspect current") from rollback_error
            raise original
        print("DEPLOY VERIFIED:", target.name, "previous:", previous.name,
              "archive SHA-256:", expected_sha, "run:", meta["run"], "attempt:", meta["attempt"], flush=True)


def assert_tip(commit, output):
    require(output.split() == [commit, "refs/heads/main"], "Stale deployment: main has advanced")


def send(archive, expected_sha, meta):
    require(os.environ.get("GITHUB_EVENT_NAME") == "push"
            and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_SHA") == meta["commit"]
            and os.environ.get("GITHUB_RUN_ID") == meta["run"], "Not an authorized main push")
    raw = archive.read_bytes()
    decode_archive(raw, expected_sha, meta)
    host = os.environ.pop("VPS_HOST")
    user = os.environ.pop("VPS_USER")
    key = os.environ.pop("VPS_SSH_KEY")
    known = os.environ.pop("VPS_KNOWN_HOSTS")
    require(user == "deploy" and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", host)
            and key.strip() and known.strip(), "Invalid deployment credentials metadata")
    with tempfile.TemporaryDirectory(prefix="saypix-ssh-") as directory:
        keyfile, knownfile = Path(directory) / "key", Path(directory) / "known_hosts"
        for path, data in ((keyfile, key), (knownfile, known)):
            path.write_text(data.rstrip("\n") + "\n")
            path.chmod(0o600)
        # Run after acquiring the GitHub production job's concurrency slot.
        tip = subprocess.run(["git", "ls-remote", "--exit-code",
                              "https://github.com/Officialsayp/maxzolotoy-com.git", "refs/heads/main"],
                             capture_output=True, text=True, check=True, timeout=20).stdout
        assert_tip(meta["commit"], tip)
        remote = shlex.join(["python3", "-B", "-c", Path(__file__).read_text(),
                            "apply", expected_sha, meta["commit"], meta["run"], meta["attempt"]])
        subprocess.run(["ssh", "-T", "-i", str(keyfile), "-o", "BatchMode=yes",
                        "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none",
                        "-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no",
                        "-o", f"UserKnownHostsFile={knownfile}", "-o", "GlobalKnownHostsFile=/dev/null",
                        "-o", "ClearAllForwardings=yes", "-o", "PasswordAuthentication=no",
                        "-o", "KbdInteractiveAuthentication=no", "-o", "ConnectTimeout=10",
                        "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
                        f"{user}@{host}", remote], input=raw, timeout=420, check=True)


def main(args):
    os.umask(0o022)
    command, *params = args
    if command == "pack" and len(params) == 5:
        dist, archive, commit, run, attempt = params
        package(Path(dist), Path(archive), provenance(commit, run, attempt))
    elif command == "send" and len(params) == 5:
        archive, expected_sha, commit, run, attempt = params
        send(Path(archive), expected_sha, provenance(commit, run, attempt))
    elif command == "apply" and len(params) == 4:
        expected_sha, commit, run, attempt = params
        require(os.getuid() != 0, "Root deployment is forbidden")
        with signals(interruption):
            # Bound a stalled SSH upload as well as archive bytes.
            old = signal.signal(signal.SIGALRM, interruption)
            signal.alarm(30)
            try:
                raw = sys.stdin.buffer.read(MAX_ARCHIVE + 1)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, old)
        apply_release(ROOT, raw, expected_sha, provenance(commit, run, attempt))
    else:
        raise RuntimeError("Invalid release command or arguments")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as error:
        print("Release operation failed:", error, file=sys.stderr)
        sys.exit(1)
