#!/usr/bin/env python3
"""Raise "latest" in app-version.json when the App Store has a newer version.

The apps read app-version.json and show a "new version" notice when their own
version is below "latest". This script keeps "latest" in step with the store so
that nobody has to edit the file by hand after a release.

Rules (kept deliberately narrow):
- only the iOS "latest" of the courses listed in IOS_APPS is ever changed
- "latest" only goes up, never down ("min" and the Android entries are never touched)
- a version must look like 1.2.3; anything else is ignored
- no user data is sent anywhere: the only request is Apple's public lookup by app id
"""
import json
import os
import re
import sys
import time
import urllib.request

FILE = "app-version.json"
# course slug in app-version.json -> App Store app id
IOS_APPS = {"my-japanese": "6824822336"}
# storefronts to ask ("" is the default one). A new version reaches the storefronts at slightly
# different times, so the lowest answer wins: the notice must not send people to a store page
# that has no update for them yet.
COUNTRIES = ["", "kh", "jp"]
VERSION = re.compile(r"^(\d{1,6})\.(\d{1,6})\.(\d{1,6})$")


def parse(value):
    if not isinstance(value, str):
        return None
    match = VERSION.match(value.strip())
    return tuple(int(part) for part in match.groups()) if match else None


def store_version(app_id):
    """The version that every storefront that answered already has (the lowest of them)."""
    seen = []
    for country in COUNTRIES:
        # Apple answers with "Cache-Control: max-age" of about a day; the extra t= makes every read a fresh one
        url = "https://itunes.apple.com/lookup?id=" + app_id + ("&country=" + country if country else "") + "&t=" + str(int(time.time()))
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                data = json.load(response)
        except Exception as error:  # network trouble is not a reason to fail the run
            print("lookup failed (%s): %s" % (country or "default", type(error).__name__))
            continue
        versions = [parse(item.get("version")) for item in (data.get("results") or []) if isinstance(item, dict)]
        versions = [version for version in versions if version]
        if versions:
            seen.append(max(versions))
    return min(seen) if seen else None


def bump(text, slug, new_text):
    """Replace only the iOS "latest" of one course, keeping the file's layout."""
    pattern = re.compile(r'("%s"\s*:\s*\{\s*"ios"\s*:\s*\{\s*"latest"\s*:\s*")(\d+\.\d+\.\d+)(")' % re.escape(slug))
    return pattern.subn(lambda match: match.group(1) + new_text + match.group(3), text, count=1)


def main():
    with open(FILE, encoding="utf-8") as handle:
        text = handle.read()
    data = json.loads(text)
    changes = []
    for slug, app_id in IOS_APPS.items():
        entry = data.get(slug, {}).get("ios") if isinstance(data.get(slug), dict) else None
        current = parse(entry.get("latest")) if isinstance(entry, dict) else None
        if current is None:
            print("%s: no iOS entry in %s, skipped" % (slug, FILE))
            continue
        found = store_version(app_id)
        if found is None:
            print("%s: the store version could not be read, nothing changed" % slug)
            continue
        if found <= current:
            print("%s: up to date (file %s, store %s)" % (slug, ".".join(map(str, current)), ".".join(map(str, found))))
            continue
        if found[0] > current[0] + 1:
            print("%s: the store version %s looks wrong next to %s, nothing changed" % (slug, found, current))
            continue
        new_text = ".".join(map(str, found))
        updated, count = bump(text, slug, new_text)
        expected = json.loads(text)
        expected[slug]["ios"]["latest"] = new_text
        if count != 1 or json.loads(updated) != expected:
            print("%s: the file layout was not recognised, nothing changed" % slug)
            continue
        text = updated
        changes.append("%s iOS latest %s" % (slug, new_text))
        print("%s: latest %s -> %s" % (slug, ".".join(map(str, current)), new_text))
    if changes:
        with open(FILE, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write("changed=%s\n" % ("true" if changes else "false"))
            handle.write("summary=%s\n" % ", ".join(changes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
