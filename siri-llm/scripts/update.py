"""Read a single pinned BabyBackup snapshot. Never execute its build or install scripts."""
import json
import os
import re
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

repo = "githubdulong/Script"
subdir = "BabyBackup/siri-llm"
root = Path(__file__).resolve().parents[1]
current = root / "upstream"
allowed = re.compile(r"(?:src/[\w.-]+\.mjs|licenses/[\w.-]+\.txt|package\.json|LICENSE|NOTICE)")


def snapshot(archive, dest, sha):
    prefix = f"Script-{sha}/{subdir}/"
    for member in archive:
        name = member.name.removeprefix(prefix)
        if name == member.name or not allowed.fullmatch(name):
            continue
        if not member.isfile() or member.size > 2_000_000:
            raise ValueError(f"Unexpected upstream entry: {name}")
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with archive.extractfile(member) as source, path.open("xb") as out:
            shutil.copyfileobj(source, out)
    for required in ("src/request.entry.mjs", "package.json", "LICENSE", "NOTICE", "licenses/NSNanoCat-util.txt"):
        if not (dest / required).is_file():
            raise ValueError(f"Missing upstream file: {required}")
    (dest / "REVISION").write_text(sha + "\n")


def main():
    api = f"https://api.github.com/repos/{repo}/commits?sha=master&path={subdir}&per_page=1"
    request = urllib.request.Request(api)
    if token := os.environ.get("GH_TOKEN"):
        request.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=30) as response:
        sha = json.load(response)[0]["sha"]
    if not re.fullmatch("[a-f0-9]{40}", sha):
        raise ValueError("Invalid upstream commit")
    print(f"https://github.com/{repo}/tree/{sha}/{subdir}")
    if (current / "REVISION").read_text().strip() == sha:
        print("Already current")
        return
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp) / "upstream"
        url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
        with urllib.request.urlopen(url, timeout=90) as data, tarfile.open(fileobj=data, mode="r|gz") as archive:
            snapshot(archive, dest, sha)
        current.rename(Path(tmp) / "previous")
        try:
            dest.rename(current)
        except OSError:
            (Path(tmp) / "previous").rename(current)
            raise


if __name__ == "__main__":
    main()
