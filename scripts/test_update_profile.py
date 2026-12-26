"""Offline checks for the generated profile cards."""
from datetime import date
from hashlib import sha256
import json
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

import update_profile as profile


def luminance(color):
    def channel(value):
        x = value / 255
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
    return sum(weight * channel(value) for weight, value in
               zip((.2126, .7152, .0722), bytes.fromhex(color[1:])))


class ProfileTests(unittest.TestCase):
    def test_paginated_stats_count_each_authored_commit_once(self):
        config = {"username": "example", "exclude_commit_repositories": []}
        repo = {"nameWithOwner": "example/demo", "isFork": False, "stargazerCount": 3,
                "defaultBranchRef": {"target": {"oid": "head"}}}
        user = {"user": {"id": "author", "repositories": {
            "nodes": [repo], "pageInfo": {"hasNextPage": False}}}}

        def page(ids, cursor=None):
            return {"repository": {"object": {"history": {
                "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor},
                "nodes": [{"oid": oid, "additions": 2, "deletions": 1} for oid in ids]}}}}

        with (
            patch.object(profile, "api", return_value={"followers": 1, "avatar_url": ""}),
            patch.object(profile, "graphql", side_effect=[user, page("ab", "next"), page("bc")]) as query,
        ):
            stats = profile.collect_stats(config, date(2026, 12, 15))
        self.assertEqual(query.call_args.kwargs["after"], "next")
        self.assertEqual((stats["commits"], stats["additions"], stats["deletions"]), (3, 6, 3))

    def test_stats_fit_and_remain_legible_in_both_themes(self):
        config = json.loads((profile.ROOT / "profile.json").read_text())
        stats = json.loads((profile.ROOT / "data/stats.json").read_text())
        stats.update(commits=100_000, repositories=1_000, deletions=12_000_000)
        for dark in (True, False):
            with self.subTest(dark=dark):
                card = ElementTree.fromstring(profile.render(config, stats, [], date(2026, 12, 15), dark))
                background = luminance(card.find("{*}rect").get("fill"))
                row_end = {}
                for item in card.findall("{*}text"):
                    row = int(item.get("y"))
                    if row < 442:
                        continue
                    lo, hi = sorted((background, luminance(item.get("fill"))))
                    self.assertGreaterEqual((hi + .05) / (lo + .05), 4.5, item.text)
                    width = len(item.text) * .6 * float(item.get("font-size"))
                    left = float(item.get("x")) - (width if item.get("text-anchor") == "end" else 0)
                    self.assertGreater(left, row_end.get(row, 0), item.text)
                    row_end[row] = left + width
                    self.assertLessEqual(row_end[row], profile.WIDTH)

    def test_card_links_follow_content_without_touching_other_images(self):
        readme = (profile.ROOT / "README.md").read_text()
        cards = {"profile-card-dark.svg": "dark", "profile-card-light.svg": "light"}
        first = profile.card_links(readme, cards)
        self.assertEqual(first, profile.card_links(first, cards))
        for name, value in cards.items():
            key = sha256(value.encode()).hexdigest()[:12]
            self.assertEqual(first.count(f"assets/{name}?v={key}"), 2 if value == "dark" else 1)
        cards["profile-card-light.svg"] = "updated"
        second = profile.card_links(first, cards)
        changes = [b for a, b in zip(first.splitlines(), second.splitlines()) if a != b]
        self.assertEqual(len(changes), 1)
        self.assertIn("profile-card-light.svg", changes[0])
