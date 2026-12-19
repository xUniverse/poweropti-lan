"""Fill the HACS repository metadata locally. No network or publishing."""

import argparse
import json
import re
from pathlib import Path

MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "poweropti_lan"
    / "manifest.json"
)
ACCOUNT = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("repository", help="GitHub OWNER/REPOSITORY")
    cli.add_argument("--maintainer", help="GitHub username if different from OWNER")
    args = cli.parse_args()
    owner, _, repo = args.repository.partition("/")
    maintainer = args.maintainer or owner
    if not (
        ACCOUNT.fullmatch(owner)
        and ACCOUNT.fullmatch(maintainer)
        and re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", repo)
        and repo not in (".", "..")
    ):
        cli.error("Use a GitHub name and repository, without a URL")
    url = f"https://github.com/{owner}/{repo}"
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data.update(
        codeowners=[f"@{maintainer}"],
        documentation=url + "#readme",
        issue_tracker=url + "/issues",
    )
    ordered = {
        key: data[key]
        for key in ["domain", "name"] + sorted(set(data) - {"domain", "name"})
    }
    MANIFEST.write_text(
        json.dumps(ordered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Prepared version {data['version']} for {owner}/{repo}. No upload was made.")


if __name__ == "__main__":
    main()
