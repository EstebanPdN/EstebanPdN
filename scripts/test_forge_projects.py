from datetime import date
import json
from pathlib import Path
import unittest
from xml.etree import ElementTree

import forge_projects as forge
from pin_images import image_links

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"username": "example", "timezone": "America/Los_Angeles"}


def release(tag, day, body="", draft=False, beta=False):
    return dict(tag_name=tag, body=body, draft=draft, prerelease=beta,
                published_at=f"2026-12-{day:02d}T01:00:00Z")


def source(items):
    return lambda path: items if "/releases?" in path else {"visibility": "public"}


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.projects = json.loads((ROOT / "data/projects.json").read_text())
        self.readme = (ROOT / "README.md").read_text()
        self.sample = dict(repo="example", name="Demo", tag="v1.0", summary="Original.")

    def test_latest_published_beta_and_changelog(self):
        items = [release("v3", 21, draft=True),
                 release("beta-02", 20, "## Changelog\n- **Fixes** A & B.\n## Installation\n- Ignore.", beta=True),
                 release("v1.0", 10)]
        rows = forge.refresh([self.sample], CONFIG, source(items))
        self.assertEqual(rows[0]["tag"], "beta-02")
        self.assertEqual(rows[0]["summary"], "Fixes A & B.")
        md, assets = forge.render(self.readme, rows, "example", date(2026, 12, 19))
        self.assertIn('/example/example/releases/tag/beta-02"', md)
        self.assertIn("Fixes A &amp; B.", md)
        for svg in assets.values():
            ElementTree.fromstring(svg)

    def test_keep_original_notes_until_tag_changes(self):
        self.assertEqual(forge.refresh([self.sample], CONFIG, source([release("v1.0", 11)])), [self.sample])
        experimental = dict(self.sample, tag=None)
        self.assertEqual(forge.refresh([experimental], CONFIG, source([])), [experimental])
        rows = forge.refresh([experimental], CONFIG, source([release("beta-01", 20, beta=True)]))
        self.assertEqual(rows[0]["summary"], "Pre-release published Dec 19, 2026.")

    def test_skip_unusable_notes(self):
        body = "## Changelog\n- " + "x" * 100 + "\n- <img src='url'>\n## Installation\n- Download."
        self.assertEqual(forge.release_summary(release("v2", 20, body), CONFIG["timezone"]),
                         "Release published Dec 19, 2026.")

    def test_abort_on_missing_data_or_markers(self):
        with self.assertRaises(ValueError):
            forge.refresh([self.sample], CONFIG, source([]))
        with self.assertRaises(ValueError):
            forge.refresh([self.sample], CONFIG, lambda _: {"visibility": "private"})
        with self.assertRaises(ConnectionError):
            forge.refresh([self.sample], CONFIG, lambda _: self.fail_request())
        with self.assertRaises(ValueError):
            forge.render("no markers", self.projects, "example", date.today())

    @staticmethod
    def fail_request():
        raise ConnectionError("Unavailable")

    def test_both_themes_month_change_and_repeat_run(self):
        day = date(2027, 1, 1)
        md, assets = forge.render(self.readme, self.projects, "example", day)
        self.assertEqual(forge.render(md, self.projects, "example", day), (md, assets))
        self.assertEqual(md.split(forge.START)[0], self.readme.split(forge.START)[0])
        self.assertEqual(md.split(forge.END)[1], self.readme.split(forge.END)[1])
        self.assertEqual(len(assets), 2 * (1 + len(self.projects)))
        for name, svg in assets.items():
            root = ElementTree.fromstring(svg)
            self.assertEqual(root.get("width"), "1040")
            self.assertIn(name + "?v=", md)
            if "projects-heading" in name:
                self.assertIn("January 2027", svg)
            else:
                self.assertEqual(root.get("height"), "30")
                self.assertEqual(len(root.findall("{*}text")), 3)
                self.assertIsNotNone(root.find("{*}path"))

    def test_pin_only_changed_images(self):
        base = "https://cdn.jsdelivr.net/gh/example/example@"
        old, new = "1" * 40, "2" * 40
        first = '/assets/profile-card-dark.svg?v=111111111111"'
        second = '/assets/forge-store-light.svg?v=222222222222"'
        before = base + old + first + base + old + second
        after = before.replace(old, "main").replace("v=111111111111", "v=333333333333")
        pinned = image_links(after, before, new)
        self.assertIn(new + first.replace("v=111111111111", "v=333333333333"), pinned)
        self.assertIn(old + second, pinned)
        self.assertEqual(image_links(after, pinned, "3" * 40), pinned)

    def test_profile_columns_and_short_link(self):
        # Check the generated output alongside the static contact and development rows.
        _, generated = forge.render(self.readme, self.projects, "example", date(2027, 9, 1))
        for theme in ("light", "dark"):
            assets = {name: svg for name, svg in generated.items() if name.endswith(f"-{theme}.svg")}
            for base in ("info-support-heading", "link-website", "link-discord", "link-patreon",
                         "development-heading", "development-paragraph", "development-process"):
                name = f"{base}-{theme}.svg"
                assets[name] = (ROOT / "assets" / name).read_text()
            for name, svg in assets.items():
                with self.subTest(name=name):
                    root = ElementTree.fromstring(svg)
                    self.assertEqual(root.get("preserveAspectRatio"), "none")
                    self.assertEqual(root.get("width"), "1040")
                    text = root.findall("{*}text")
                    if name.startswith("link-"):
                        self.assertEqual(text[0].get("x"), "87")
                        if name.startswith("link-website-"):
                            self.assertIn('translate(56 1)', svg)
                        else:
                            self.assertEqual(root.find("{*}svg").get("x"), "56")
                    else:
                        self.assertEqual(text[0].get("x"), "22" if "-heading-" in name else "56")
                    if name.startswith("link-discord-"):
                        self.assertEqual(text[-1].text, "estebanpdn.github.io/discord")
        self.assertIn('href="https://estebanpdn.github.io/discord"', self.readme)
