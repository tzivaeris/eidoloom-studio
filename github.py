"""GitHub pull requests for the agent (2026-12-20): the few REST calls Studio needs, and a push that never lets the token near the
project. Standard library only.

The token belongs to a person (data/github/, private) and is used by Studio itself: it is never in the model's text, in a command's
environment, in a process's arguments or in the folder's container. The branch leaves the folder as a bundle (made where the
folder's Git runs), goes into an empty repository of Studio's own with no settings of the project's, and is pushed from there.
"""
import json, os, re, shutil, subprocess, tempfile, urllib.error, urllib.parse, urllib.request

NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}")
MAX_DIFF = 60000
MAX_TEXT = 4000


class GitHubError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class KeepToken(urllib.request.HTTPRedirectHandler):
    """Follows a redirect (a renamed repository) without the token when it leads to another server."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.headers.pop("Authorization", None)
        return new


OPENER = urllib.request.build_opener(KeepToken)


def repo_of(remote, site):
    """"owner/name" of a remote's address on this GitHub, or ""."""
    host = urllib.parse.urlsplit(site).netloc or site.rstrip("/")
    for start in (site.rstrip("/") + "/", f"git@{host}:", f"ssh://git@{host}/", f"https://{host}/"):
        if remote.startswith(start):
            name = remote[len(start):].removesuffix("/").removesuffix(".git")
            return name if NAME_RE.fullmatch(name) and not name.endswith(("/.", "/..")) else ""
    rest = re.match(r"https://[^/@\s]+@(.+)", remote)           # https://name@github.com/…
    return repo_of("https://" + rest.group(1), site) if rest else ""


PAGE = 100            # GitHub's largest page
MOST = 1000           # items read from one list at most


class GitHub:
    def __init__(self, api, token):
        self.api, self.token = api.rstrip("/"), token

    def call(self, method, path, body=None, accept="application/vnd.github+json", timeout=30):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.api + path, data=data, method=method, headers={
            "Accept": accept, "Authorization": "Bearer " + self.token, "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "eidoloom",
            **({"Content-Type": "application/json"} if data else {})})
        try:
            with OPENER.open(req, timeout=timeout) as res:
                raw = res.read(20 * 2**20)
        except urllib.error.HTTPError as exc:
            raise GitHubError(exc.code, self.why(exc)) from None
        except (OSError, ValueError) as exc:
            raise GitHubError(0, f"GitHub did not answer: {getattr(exc, 'reason', exc)}") from None
        if accept.endswith("diff"):
            return raw.decode("utf-8", "replace")
        return json.loads(raw) if raw else None

    @staticmethod
    def why(exc):
        try:
            said = json.loads(exc.read(100000))
            detail = "; ".join(str(e.get("message") or e.get("code") or "") if isinstance(e, dict) else str(e) for e in said.get("errors") or [])
            text = str(said.get("message") or "") + (f" ({detail})" if detail else "")
        except (ValueError, AttributeError, OSError):
            text = ""
        hint = {401: "the GitHub token is not accepted (it may have expired)",
                403: "the GitHub token may not do this: it needs Contents and Pull requests, read and write, for this repository, or the rate limit was reached",
                404: "not found, or the GitHub token does not cover this repository"}.get(exc.code, f"GitHub answered {exc.code}")
        return f"{hint}: {text}" if text else hint

    def user(self):
        return self.call("GET", "/user")

    def repo(self, repo):
        return self.call("GET", f"/repos/{repo}")

    def every(self, path, key=None, most=MOST):
        """Every page of a list, up to `most` items: GitHub gives at most 100 a page, and a long review has more."""
        out, page = [], 1
        while len(out) < most:
            got = self.call("GET", f"{path}{'&' if '?' in path else '?'}per_page={PAGE}&page={page}")
            items = ((got or {}).get(key) if key else got) or []
            out += items
            if len(items) < PAGE:
                break
            page += 1
        return out[:most]

    def pulls(self, repo, state="open"):
        return [pull_row(p) for p in self.every(f"/repos/{repo}/pulls?state={state}", most=300)]

    def pull(self, repo, number):
        """Everything about one: its text, the diff, the conversation, the comments on lines and the checks."""
        p = self.call("GET", f"/repos/{repo}/pulls/{number}")
        out = {**pull_row(p), "body": p.get("body") or "", "base": p["base"]["ref"], "files": p.get("changed_files"), "added": p.get("additions"),
               "removed": p.get("deletions"), "mergeable": p.get("mergeable"), "sha": p["head"]["sha"]}
        out["diff"] = self.call("GET", f"/repos/{repo}/pulls/{number}", accept="application/vnd.github.diff")
        out["talk"] = [{"by": who(c), "text": c.get("body") or "", "at": c.get("created_at")} for c in self.every(f"/repos/{repo}/issues/{number}/comments")]
        out["talk"] += [{"by": who(r), "text": f"[{(r.get('state') or '').lower().replace('_', ' ')}] {r.get('body') or ''}", "at": r.get("submitted_at")}
                        for r in self.every(f"/repos/{repo}/pulls/{number}/reviews") if r.get("body") or r.get("state") != "COMMENTED"]
        out["talk"].sort(key=lambda t: t["at"] or "")
        out["lines"] = [{"id": c["id"], "reply_to": c.get("in_reply_to_id"), "by": who(c), "path": c.get("path"), "line": c.get("line") or c.get("original_line"), "text": c.get("body") or ""}
                        for c in self.every(f"/repos/{repo}/pulls/{number}/comments")]
        try:
            runs = self.every(f"/repos/{repo}/commits/{out['sha']}/check-runs", key="check_runs", most=300)
        except GitHubError:                   # a fine-grained token may not cover checks
            runs = None
        out["checks"] = None if runs is None else [{"name": r.get("name"), "state": r.get("conclusion") or r.get("status"), "url": r.get("html_url"),
                                                    "says": ((r.get("output") or {}).get("summary") or "")[:500]} for r in runs]
        return out

    def open_for(self, repo, branch):
        """The open pull request of a branch of this repository, or None."""
        found = self.call("GET", f"/repos/{repo}/pulls?state=open&head={urllib.parse.quote(repo.split('/')[0] + ':' + branch)}")
        return pull_row(found[0]) if found else None

    def open(self, repo, branch, base, title, body, draft):
        return pull_row(self.call("POST", f"/repos/{repo}/pulls", {"title": title, "head": branch, "base": base, "body": body, "draft": bool(draft)}))

    def edit(self, repo, number, title, body):
        return pull_row(self.call("PATCH", f"/repos/{repo}/pulls/{number}", {"title": title, **({"body": body} if body else {})}))

    def comment(self, repo, number, text):
        return self.call("POST", f"/repos/{repo}/issues/{number}/comments", {"body": text}).get("html_url")

    def reply(self, repo, number, comment, text):
        return self.call("POST", f"/repos/{repo}/pulls/{number}/comments/{comment}/replies", {"body": text}).get("html_url")

    def review(self, repo, number, sha, text, notes):
        return self.call("POST", f"/repos/{repo}/pulls/{number}/reviews", {"commit_id": sha, "event": "COMMENT", "body": text,
                         "comments": [{"path": n["path"], "line": n["line"], "side": "RIGHT", "body": n["text"]} for n in notes]}).get("html_url")


def who(item):
    return (item.get("user") or {}).get("login") or "someone"


def pull_row(p):
    return {"number": p["number"], "title": p.get("title") or "", "by": who(p), "branch": p["head"]["ref"], "state": p.get("state"), "draft": bool(p.get("draft")), "url": p.get("html_url")}


def new_lines(diff):
    """{path: the line numbers of the new side that a diff shows}: GitHub takes comments on these only."""
    out, path, old, new, at = {}, None, 0, 0, 0
    for line in diff.splitlines():
        if old > 0 or new > 0:                     # inside a hunk, whatever the line looks like
            if line[:1] == "-":
                old -= 1
            elif line[:1] != "\\":
                if path:
                    out[path].add(at)
                old, new, at = old - (line[:1] != "+"), new - 1, at + 1
        elif line.startswith("+++ "):
            path = line[6:].rstrip("\t") if line.startswith("+++ b/") else None
            if path:
                out[path] = set()
        elif (m := re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)):
            old, at, new = int(m.group(1) or 1), int(m.group(2)), int(m.group(3) or 1)
    return out


def push(bundle, branch, address, token, timeout=300):
    """Pushes the branch a bundle holds to the same name at `address`. Never forced: what others pushed there stays."""
    work = tempfile.mkdtemp(prefix="studio-push-")
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": work, "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}
    if address.startswith("https://"):       # in the environment of Studio's own git only, not in its arguments
        import base64
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"http.{address}.extraHeader",
                   GIT_CONFIG_VALUE_0="Authorization: Basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode())
    try:
        path = os.path.join(work, "branch.bundle")
        with open(path, "wb") as fh:
            fh.write(bundle)
        ref = f"refs/heads/{branch}"
        for argv in (["init", "-q", "--bare", "repo"], ["-C", "repo", "fetch", "-q", path, f"{ref}:{ref}"], ["-C", "repo", "push", "-q", address, f"{ref}:{ref}"]):
            proc = subprocess.run(["git", *argv], cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
            if proc.returncode:
                said = (proc.stderr or proc.stdout).replace(token, "…").replace(work, "").strip()
                if "non-fast-forward" in said or "fetch first" in said or "[rejected]" in said:
                    raise GitHubError(409, f"the branch {branch} on GitHub has commits that are not here, so it was not pushed. Nothing is ever forced: bring them in first, or use another branch name")
                raise GitHubError(400, "git could not push: " + said[-500:])
    except subprocess.TimeoutExpired:
        raise GitHubError(504, "the push took too long") from None
    finally:
        shutil.rmtree(work, ignore_errors=True)
