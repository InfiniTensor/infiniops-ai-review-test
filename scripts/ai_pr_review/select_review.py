"""Resolve manual commands and deduplicate automatic member reviews."""

import json
import os
from pathlib import Path

from collect_context import Config, _paginated, _request


def eligible(pr: dict, event: dict) -> bool:
    if pr["state"] != "open":
        return False
    if "comment" in event:
        comment = event["comment"]
        return comment["author_association"] in {
            "MEMBER",
            "OWNER",
            "COLLABORATOR",
        } and comment["body"] in {"/ai-pr-review", "/ai-pr-review --recheck"}
    return (
        event["action"] in {"opened", "ready_for_review"}
        and pr["author_association"] == "MEMBER"
        and pr["user"]["type"] == "User"
        and not pr["draft"]
        and pr["head"]["sha"] == event["pull_request"]["head"]["sha"]
    )


def reviewed(reviews, sha: str) -> bool:
    return any(
        r["user"]["login"] == "github-actions[bot]"
        and r["commit_id"] == sha
        and (r.get("body") or "").startswith(("## AI 代码审查 ·", "## AI PR Review ·"))
        for r in reviews
    )


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    number = (event.get("pull_request") or event["issue"])["number"]
    owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
    cfg = Config(
        owner,
        repo,
        number,
        Path("context"),
        os.environ["GITHUB_TOKEN"],
        os.environ["GITHUB_API_URL"],
    )
    path = f"repos/{cfg.repo_slug}/pulls/{number}"
    pr = _request(cfg, path)
    if not eligible(pr, event):
        print("Skipped ineligible or stale event.")
        return
    sha = pr["head"]["sha"]
    if "comment" in event:
        cid = event["comment"]["id"]
        _request(
            cfg,
            f"repos/{cfg.repo_slug}/issues/comments/{cid}/reactions",
            payload={"content": "eyes"},
        )
    elif reviewed(_paginated(cfg, path + "/reviews"), sha):
        print("Skipped an automatically triggered duplicate review.")
        return
    with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
        print(f"number={number}\nhead_sha={sha}\nrun=true", file=stream)


if __name__ == "__main__":
    main()
