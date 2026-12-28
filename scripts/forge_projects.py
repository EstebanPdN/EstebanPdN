"""Refresh only the hand-picked rows of the public Forge profile."""
from datetime import datetime
from hashlib import sha256
from html import escape
import re
from urllib.parse import quote
from zoneinfo import ZoneInfo

START = "  <!-- forge-projects:start -->"
END = "  <!-- forge-projects:end -->"
STYLE = '<style>text{font-family:SFMono-Regular,Consolas,Liberation Mono,monospace;font-size:16px;font-variant-ligatures:none}</style>'


def release_summary(release, timezone):
    """Use a complete short changelog item, never a fragment of a long one."""
    in_changes = False
    for line in (release.get("body") or "").splitlines():
        line = line.strip()
        if line.startswith("#"):
            in_changes = line.lstrip("# ").lower() in ("changelog", "what's new", "what’s new")
        if not in_changes or not re.match(r"^[-*+]\s+", line):
            continue
        text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", line[2:])
        text = text.replace("**", "").replace("`", "").strip()
        if (text and len(text) <= 59 and text.isascii() and text.isprintable()
                and not re.search(r"https?://|[<>]|!\[", text)):
            return text
    stamp = datetime.fromisoformat(release["published_at"].replace("Z", "+00:00"))
    day = stamp.astimezone(ZoneInfo(timezone)).date()
    kind = "Pre-release" if release["prerelease"] else "Release"
    return f"{kind} published {day:%b} {day.day}, {day.year}."


def refresh(projects, config, api):
    result = []
    for project in projects:
        repo = project["repo"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
            raise ValueError("Invalid project repository")
        path = f"repos/{config['username']}/{repo}"
        if api(path)["visibility"] != "public":
            raise ValueError(f"{repo} is not public")
        # Publication order can differ from tag or draft creation order.
        releases = []
        page = 1
        while True:
            batch = api(f"{path}/releases?per_page=100&page={page}")
            releases.extend(r for r in batch if not r["draft"] and r["published_at"])
            if len(batch) < 100:
                break
            page += 1
        latest = max(releases, key=lambda r: r["published_at"], default=None)
        if latest is None and project["tag"]:
            raise ValueError(f"No published releases found for {repo}")
        if latest and latest["tag_name"] != project["tag"]:
            project = dict(project, tag=latest["tag_name"],
                           summary=release_summary(latest, config["timezone"]))
        result.append(project)
    return result


def graphic(theme, label, fields):
    dark = theme == "dark"
    text, link, version, muted = (("#c9d1d9", "#a5d6ff", "#ffa657", "#616e7f")
                                  if dark else ("#24292f", "#0550ae", "#953800", "#8c959f"))
    # Match the 22px section margin and 56px text column of the contact rows.
    # Avoid centering a narrower viewBox when the scaled height rounds to whole pixels.
    height = 30 if fields else 44
    title = escape(label, quote=True)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{height}" '
        f'viewBox="0 0 1040 {height}" preserveAspectRatio="none" role="img" aria-label="{title}"><title>{title}</title>',
        STYLE,
    ]
    if fields:
        for x, color, field in zip((56, 280, 424), (link, version, text), fields):
            lines.append(f'<text x="{x}" y="20" fill="{color}">{escape(field, quote=False)}</text>')
        lines.append(f'<path d="M1004 20L1015 9M1006 9H1015V18" fill="none" stroke="{link}" '
                     'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>')
    else:
        start = 22 + (len(label) + 1) * 9.6
        lines.extend([f'<text x="22" y="30" fill="{text}">{title}</text>',
                      f'<line x1="{start:.1f}" y1="26" x2="1018" y2="26" stroke="{muted}" stroke-dasharray="4 3"/>'])
    return "\n".join(lines + ["</svg>", ""])


def render(readme, projects, username, today):
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(END) < readme.index(START):
        raise ValueError("Missing or ambiguous Forge section")
    assets, rows = {}, []
    base = f"https://cdn.jsdelivr.net/gh/{username}/{username}@main/assets/"

    def add(slug, label, fields=None, url=None):
        links = {}
        for theme in ("dark", "light"):
            filename = f"forge-{slug}-{theme}.svg"
            if filename in assets:
                raise ValueError("Duplicate Forge project")
            svg = graphic(theme, label, fields)
            assets[filename] = svg
            links[theme] = base + filename + "?v=" + sha256(svg.encode()).hexdigest()[:12]
        row = f"""<picture>
    <source media="(prefers-color-scheme: dark)" srcset="{links['dark']}">
    <source media="(prefers-color-scheme: light)" srcset="{links['light']}">
    <img src="{links['dark']}" alt="{escape(label)}" width="1040" align="left">
  </picture>"""
        rows.append('  ' + (f'<a href="{escape(url)}">{row}</a>' if url else row))

    add("projects-heading", f"Esteban’s Forge · {today:%B %Y}")
    for entry in projects:
        repo, tag = entry["repo"], entry["tag"]
        name, note = entry["name"], entry["summary"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo) or len(name) > 22 or len(note) > 59:
            raise ValueError(f"Check the project row for {name}")
        url = f"https://github.com/{username}/{repo}"
        if tag:
            url += "/releases/tag/" + quote(tag, safe="")
        version = tag or "Experimental"
        short = version if len(version) <= 13 else version[:12] + "…"
        slug = repo.replace(".", "-").removeprefix("forge-")
        add(slug, f"{name} · {version} — {note}", (name, short, note), url)
    return readme.split(START)[0] + "\n".join([START, *rows, END]) + readme.split(END)[1], assets
