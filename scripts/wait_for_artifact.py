"""Wait for the exact uploaded artifact to become visible in the run's REST list."""
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def wait_for_artifact(fetch, artifact_id, name, *, timeout=90,
                      clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + timeout
    delay = 2
    while clock() < deadline:
        try:
            data = fetch(min(10, deadline - clock()))
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"Artifact list API HTTP {exc.code}") from None
        except (URLError, TimeoutError):
            pass
        else:
            if not isinstance(data.get("artifacts"), list):
                raise RuntimeError("Unexpected artifact list response")
            matches = [a for a in data["artifacts"] if a.get("id") == artifact_id]
            if matches:
                if (len(matches) != 1 or matches[0].get("name") != name
                        or matches[0].get("expired") is not False):
                    raise RuntimeError("Artifact metadata does not match expected release")
                print(f"Artifact {artifact_id} visible in current run", flush=True)
                return
        remaining = deadline - clock()
        if remaining <= 0:
            break
        sleep(min(delay, remaining))
        delay = min(delay * 2, 8)
    raise RuntimeError(f"Artifact {artifact_id} not visible within {timeout}s")


def main():
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["BUILD_ATTEMPT"]
    artifact = os.environ["ARTIFACT_ID"]
    sha = os.environ["GITHUB_SHA"]
    if (not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
            or not re.fullmatch(r"[1-9][0-9]*", run_id)
            or not re.fullmatch(r"[1-9][0-9]*", artifact)
            or not re.fullmatch(r"[a-f0-9]{40}", sha)
            or not re.fullmatch(r"[1-9][0-9]{0,5}", attempt)):
        raise SystemExit("Invalid artifact or run identity")
    url = f"https://api.github.com/repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100"
    request = Request(url, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    opener = build_opener(NoRedirect())

    def fetch(timeout):
        with opener.open(request, timeout=timeout) as response:
            return json.load(response)

    wait_for_artifact(fetch, int(artifact), f"saypix-{sha}-{run_id}-{attempt}")


if __name__ == "__main__":
    main()
