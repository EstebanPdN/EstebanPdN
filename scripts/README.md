# Profile card maintenance

The Update profile workflow runs daily at 08:17 UTC, after midnight in
Los Angeles. It can also run manually from GitHub Actions. It updates the
ASCII portrait, public GitHub statistics and the existing Forge project rows
in both themes. Personal fields live in `profile.json`.

`data/projects.json` keeps the selected projects in display order. Edit a
summary there to override it for the current tag. The script keeps that text
until a different release becomes the newest by publication date. It includes
public prereleases, skips drafts and keeps projects without a release marked
Experimental. For a new release it uses a short English changelog bullet if
one fits, otherwise the local publication date. The heading uses the current
month in Los Angeles. Links open the release or the repository if unreleased.

The script replaces only the marked project block and the card image keys
in the README. Changed graphics get new cache keys. A failed request stops
the run before the commit step. If nothing changed, the workflow skips the
commit. When images change, the workflow commits them first, then runs
`python scripts/pin_images.py` to link the README to that exact revision.
Both commits are pushed together so cached graphics cannot mask new data.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s scripts
python scripts/update_profile.py
```

Use `--offline --date YYYY-MM-DD` for a deterministic preview using the
saved stats, project records and portrait. Online runs use the workflow
token or an authenticated local GitHub CLI.
