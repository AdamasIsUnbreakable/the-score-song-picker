"""Trusted GitHub.com metadata reader. Adapt these patterns on the default branch."""
import json
import os
import re
import sys
import urllib.request as http

STRICT = re.compile(
    r"(^|/)(CLAUDE\.md|README\.md|scripts|tools|vendor|test[-_]support|pnpm-lock\.yaml|index\.html|lame|\.nojekyll)(/|$)|"
    r"(^|/)(\.github|scripts/test_guard|\.cargo|fixtures?|__fixtures__|__mocks__|"
    r"mocks?|fakes?|snapshots?|__snapshots__|goldens?|testdata|testutils|test_helpers|"
    r"promises?|helpers|support)(/|$)|"
    r"(^|/)(conftest|setup|teardown|globalsetup|__init__|promises?|testing|"
    r"package(-lock)?|cargo|pyproject|pytest|tox|go|makefile|pom|build|"
    r"requirements|agents|codeowners|jest|vitest|playwright|cypress|"
    r"fake_|mock_|fixture|test_guard|integrity\.|\.git|\.coveragerc)|"
    r"\.(snap|lock|csproj|gradle)$", re.I)
TEST = re.compile(r"(^|/)(tests?|__tests__|specs?|screens|e2e|integration|__test__)(/|$)|"
                  r"(^|/)test[^/]*\.|[._-](test|spec)s?\.|(Test|Tests|Spec)\.", re.I)
CASE = re.compile(r"(^|/)test_[^/]+\.py$|_test\.(py|go)$|\.(spec|test)\.[cm]?[jt]sx?$")
INLINE = re.compile(r"\bassert(?:\.|\s)|unittest\.|node:test|#\[(?:\w+::)?test\]|@Test\b|\b(?:it|describe|test)\s*\(|"
                    r"\bdef test_|\bcfg!?\(.*test|NODE_ENV.*test|PYTEST_CURRENT_TEST|"
                    r"under_test|running_in_test|is_testing", re.I)
OFF = re.compile(r"\b(pending|todo|skip\w*|xfail|ignore|disabled|only|xit|xdescribe|fit|fdescribe|"
                 r"todo|beforeAll|afterAll|mock|monkeypatch|autouse|TestMain)\b|"
                 r"assert\s*\(?\s*true\b|\.catch\s*\(", re.I)
CHECK = re.compile(r"\b(fail|deepEqual|strictEqual|assert\w*|expect|verify|require|Should\w*)\b", re.I)


def classify(file):
    path = file["filename"]
    status = file["status"]
    paths = [path]
    if status == "renamed":
        paths.append(file["previous_filename"])
    if any(STRICT.search(p) for p in paths):
        return "review: infrastructure, fixture or promise"
    test = any(TEST.search(p) or CASE.search(p) for p in paths)
    patch = file.get("patch", "")
    lines = patch.splitlines()
    plus = [s[1:] for s in lines if s.startswith("+")]
    minus = [s[1:] for s in lines if s.startswith("-")]
    if status == "removed" and test:
        return "review: test file removed"
    if status not in ("added", "modified", "removed") or not patch or (
            len(plus), len(minus)) != (file["additions"], file["deletions"]):
        return "review: move, incomplete or opaque diff"
    if any(OFF.search(s) for s in plus) and (test or INLINE.search(patch)):
        return "review: possible disabling, global hook or weak check"
    if test:
        if status == "added" and CASE.search(path) and any(CHECK.search(s) for s in plus):
            return "addition: candidate new test, verify coverage"
        if any(CHECK.search(s) for s in minus):
            return "review: assertion removed or expectation changed"
        return "review: existing test edit or unclassified test support"
    if INLINE.search(patch):
        return "review: possible inline test or test-aware code"
    return "ordinary"


def inspect(files, count):
    if not 0 < count <= 3000 or len(files) != count or len(
            {f["filename"] for f in files}) != count:
        raise ValueError("incomplete file list")
    return [(classify(f), f["filename"]) for f in files]


def consent(comments, owner, number, base, head):
    expected = f"Accept test changes #{number} {base} {head}"
    return any(c["user"]["id"] == owner and c["user"]["type"] == "User"
               and c["performed_via_github_app"] is None
               and c["created_at"] == c["updated_at"]
               and c["body"] == expected for c in comments)


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api(path, data=None):
    url = "https://api.github.com/repos/" + os.environ["GITHUB_REPOSITORY"] + path
    req = http.Request(url, json.dumps(data).encode() if data else None,
                       {"Authorization": "Bearer " + os.environ["GUARD_TOKEN"],
                        "Content-Type": "application/json"})
    with http.build_opener(NoRedirect).open(req, timeout=20) as res:
        return json.load(res)


def pages(path, limit):
    for page in range(1, limit + 1):
        rows = api(f"{path}?per_page=100&page={page}")
        if not isinstance(rows, list):
            raise ValueError()
        yield from rows
        if len(rows) < 100:
            return
    raise ValueError("pagination cap")


def pair(pr, branch):
    if pr["base"]["ref"] != branch or pr["state"] != "open":
        raise ValueError()
    shas = tuple(pr[k]["sha"] for k in ("base", "head"))
    if not all(re.fullmatch("[a-f0-9]{40}", s) for s in shas):
        raise ValueError()
    return shas


def run(event):
    repo = event["repository"]
    owner = repo["owner"]
    if owner["type"] != "User" or repo["full_name"] != os.environ["GITHUB_REPOSITORY"]:
        raise ValueError()
    number = int((event.get("pull_request") or event["issue"])["number"])
    path = f"/pulls/{number}"
    pr = api(path)
    base, head = pair(pr, repo["default_branch"])

    def mark(state, detail):
        api("/statuses/" + head, dict(context="Test integrity / review", state=state,
            description=detail, target_url="https://github.com/" + repo["full_name"]
            + "/actions/runs/" + os.environ["GITHUB_RUN_ID"]))

    mark("pending", "Inspecting test changes")
    findings = inspect(list(pages(path + "/files", 31)), pr["changed_files"])
    review = False
    for reason, filename in findings:
        if reason != "ordinary":
            print(reason, json.dumps(filename, ensure_ascii=True).replace(":", r"\u003a"))
        review |= reason.startswith("review:")
    accepted = review and consent(pages(f"/issues/{number}/comments", 50),
                                  owner["id"], number, base, head)
    if pair(api(path), repo["default_branch"]) != (base, head):
        raise ValueError()
    print("PR", number, "base", base, "head", head)
    if review and not accepted:
        mark("failure", "Owner review required. See run log for flagged files.")
        return 1
    mark("success", "Owner accepted this revision" if accepted else
         "No flagged edits detected. Verify coverage separately.")
    return 0


if __name__ == "__main__":
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf8") as stream:
            sys.exit(run(json.load(stream)))
    except Exception:
        sys.exit("Inspection incomplete. Do not merge. Check event, scope, permissions and API limits.")
