"""Read-only PR triage for the owner-controlled SAW_ALL_GOD repository.

This is evidence for a reviewer, not GitHub approval, CI verification or merge authority.
"""
import argparse
import json
import re
from .github_api import GitHubClient, GitHubError

REPOSITORY = "ittepong92-prog/SAW_ALL_GOD"
_ACTOR = re.compile(r"^[A-Za-z0-9-]{1,39}$")
_SHA = re.compile(r"^[a-f0-9]{40}$")


def _label(value, limit=200):
    if not isinstance(value, str):
        raise ValueError("Missing PR label")
    return "".join(c if c.isprintable() else " " for c in value)[:limit]


def classify_queue(pulls, *, actor):
    if not isinstance(actor, str) or not _ACTOR.fullmatch(actor):
        raise ValueError("Unknown authenticated actor")
    if not isinstance(pulls, list) or len(pulls)>100:
        raise ValueError("Invalid or oversized PR listing")
    items=[]; seen=set()
    for p in pulls:
        try:
            n=p["number"]; head=p["head"]; base=p["base"]; author=p["user"]["login"]
            if (type(n) is not int or n<1 or n in seen or p["state"]!="open"
                or type(p["draft"]) is not bool or not _ACTOR.fullmatch(author)
                or not _SHA.fullmatch(head["sha"]) or not _SHA.fullmatch(base["sha"])
                or base["repo"]["full_name"]!=REPOSITORY):
                raise ValueError("Invalid PR data")
            title=_label(p["title"]); head_ref=_label(head["ref"]); base_ref=_label(base["ref"])
            head_repo=head["repo"]["full_name"] if head["repo"] is not None else None
            if head_repo is not None and not isinstance(head_repo,str):
                raise ValueError("Invalid head repository")
        except (KeyError,TypeError,AttributeError):
            raise ValueError("Incomplete PR data") from None
        seen.add(n); same=author.casefold()==actor.casefold()
        blockers=["ci_and_current_diff_not_verified","native_repository_rules_apply"]
        if same: blockers.append("self_review_unavailable")
        if p["draft"]:
            status="draft"; blockers.append("draft_not_ready")
        elif head_repo!=REPOSITORY:
            status="external_head"; blockers.append("outside_authorized_repository")
        elif base_ref!="main":
            status="non_default_target"; blockers.append("different_target_branch")
        else:
            status="review_required"
        items.append({"number":n,"title":title,"head_ref":head_ref,"head_sha":head["sha"],
            "base_ref":base_ref,"base_sha":base["sha"],"same_author":same,
            "status":status,"blockers":blockers,"merge_authorized":False,
            "url":f"https://github.com/{REPOSITORY}/pull/{n}"})
    order={"review_required":0,"draft":1,"non_default_target":2,"external_head":3}
    items.sort(key=lambda x:(order[x["status"]],-x["number"]))
    return {"repository":REPOSITORY,"actor":actor,"count":len(items),
        "complete":len(pulls)<100,"items":items,"trust":"untrusted_repository_data",
        "paid_model_calls":0,"github_writes":0,
        "note":"Read-only inventory, not a CI verdict, approval, or permission grant."}


def read_queue(client):
    actor=client.request("GET","/user")["login"]
    pulls=client.request("GET","/repos/"+REPOSITORY+"/pulls?state=open&per_page=100")
    return classify_queue(pulls,actor=actor)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",help="Optional saved PR list JSON (offline; requires --actor)")
    parser.add_argument("--actor",help="Authenticated actor for offline snapshots only")
    args=parser.parse_args()
    try:
        if args.input:
            if not args.actor:parser.error("--input requires --actor")
            with open(args.input,encoding="utf-8") as f:
                report=classify_queue(json.load(f),actor=args.actor)
        else:
            if args.actor:parser.error("--actor is only for offline snapshot analysis")
            report=read_queue(GitHubClient())
    except (GitHubError,ValueError,KeyError,OSError,json.JSONDecodeError):
        parser.exit(1,"Unable to verify PR inventory. No GitHub write was performed.\n")
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
