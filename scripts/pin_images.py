"""Point changed profile graphics at the Git commit containing those exact bytes."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
IMAGE = re.compile(
    r'(https://cdn\.jsdelivr\.net/gh/[^/"]+/[^/@"]+@)(main|[0-9a-f]{40})'
    r'/(assets/(?:profile-card|forge-[\w-]+|info-support-heading|link-[\w-]+|development-[\w-]+)-(?:light|dark)\.svg)\?v=([0-9a-f]{12})(?=")'
)


def image_links(readme, previous, revision="main"):
    """Keep the previous immutable URL for each unchanged image."""
    saved = {(m[1], m[3], m[4]): m[2] for m in IMAGE.finditer(previous) if m[2] != "main"}

    def replace(match):
        base, _, file, key = match.groups()
        ref = saved.get((base, file, key), revision)
        return f"{base}{ref}/{file}?v={key}"

    return IMAGE.sub(replace, readme)


def main():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    path = ROOT / "README.md"
    md = path.read_text()
    revision = git("rev-parse", "HEAD").decode().strip()
    updated = image_links(md, git("show", "HEAD:README.md").decode(), revision)
    for file, key in {(m[3], m[4]) for m in IMAGE.finditer(updated)}:
        if sha256(git("show", f"HEAD:{file}")).hexdigest()[:12] != key:
            raise ValueError(f"Commit the generated image before publishing {file}")
    path.write_text(updated)


if __name__ == "__main__":
    main()
