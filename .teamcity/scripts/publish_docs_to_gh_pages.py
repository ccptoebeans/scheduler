# Copyright © 2026 CCP ehf.
"""
Publish a component's generated HTML documentation to its GitHub Pages branch.

The resulting layout of the pages branch is:

    /index.html          redirects to latest/
    /latest/             copy of the highest semantic version published
    /<version tag>/      documentation for that version, e.g. /v1.6.0/
    /versions.json       machine readable list of published versions
    /versions.html       human readable list of published versions
    /.nojekyll           stops GitHub Pages from dropping Sphinx's _static/ etc.

"Latest" is the highest stable semantic version. Pre-releases (e.g. v2.0.0-rc.1) are published
under their own tag, but only become "latest" if no stable version has been published yet.

Authentication: if GITHUB_TOKEN is set it is passed to git as an HTTP header via GIT_CONFIG_*
environment variables, so it never shows up on a command line or in the remote URL.

Only the Python standard library is used, so this runs on any agent with python3 and git.
"""

import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from functools import cmp_to_key
from pathlib import Path

SEMVER_RE = re.compile(
    r"^v?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)

# Sphinx build byproducts that must not be published
IGNORED_BUILD_FILES = (".doctrees", ".buildinfo")


def parse_semver(name):
    match = SEMVER_RE.match(name)
    if not match:
        return None
    prerelease = match.group("prerelease")
    return (
        int(match.group("major")),
        int(match.group("minor")),
        int(match.group("patch")),
        prerelease.split(".") if prerelease else [],
    )


def compare_semver(a, b):
    """Semantic version precedence (https://semver.org/#spec-item-11). Build metadata is ignored."""
    va, vb = parse_semver(a), parse_semver(b)
    if va[:3] != vb[:3]:
        return -1 if va[:3] < vb[:3] else 1
    pa, pb = va[3], vb[3]
    if pa == pb:
        return 0
    if not pa:
        return 1  # a release has higher precedence than any of its pre-releases
    if not pb:
        return -1
    for ia, ib in zip(pa, pb):
        if ia == ib:
            continue
        if ia.isdigit() and ib.isdigit():
            return -1 if int(ia) < int(ib) else 1
        if ia.isdigit():
            return -1  # numeric identifiers have lower precedence than alphanumeric ones
        if ib.isdigit():
            return 1
        return -1 if ia < ib else 1
    return -1 if len(pa) < len(pb) else 1


def sort_versions_descending(versions):
    return sorted(versions, key=cmp_to_key(compare_semver), reverse=True)


def pick_latest(versions):
    stable = [v for v in versions if not parse_semver(v)[3]]
    candidates = stable or list(versions)
    return sort_versions_descending(candidates)[0] if candidates else None


def resolve_version(explicit_version, ref_name):
    """Use the explicitly requested version, otherwise the tag the build is running on."""
    candidate = (explicit_version or "").strip()
    source = "--version"
    if not candidate:
        candidate = (ref_name or "").strip()
        source = "--ref-name"
        for prefix in ("refs/tags/", "tags/"):
            if candidate.startswith(prefix):
                candidate = candidate[len(prefix):]
    if not parse_semver(candidate):
        raise SystemExit(
            f"error: '{candidate}' (from {source}) is not a semantic version tag such as v1.2.3. "
            "Run the build on a release tag, or set the version to publish explicitly."
        )
    return candidate


def git(args, cwd=None, env=None, check=True, capture=False):
    print(f"> git {' '.join(args)}", flush=True)
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        check=check,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )


def git_env(token):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {basic}"
    return env


def checkout_pages_branch(remote_url, branch, work_dir, env):
    exists = git(["ls-remote", "--exit-code", "--heads", remote_url, branch], env=env, check=False, capture=True)
    if exists.returncode == 0:
        git(["clone", "--quiet", "--depth", "1", "--single-branch", "--branch", branch, remote_url, str(work_dir)], env=env)
    elif exists.returncode == 2:
        print(f"Branch '{branch}' does not exist yet on {remote_url}, it will be created.")
        git(["init", "--quiet", str(work_dir)], env=env)
        git(["remote", "add", "origin", remote_url], cwd=work_dir, env=env)
        git(["checkout", "--quiet", "--orphan", branch], cwd=work_dir, env=env)
    else:
        raise SystemExit(f"error: unable to query {remote_url} (git ls-remote exit code {exists.returncode})")


def copy_docs(source, destination):
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(*IGNORED_BUILD_FILES))


def redirect_page(target, title):
    target = html.escape(target, quote=True)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html.escape(title)}</title>
  <meta http-equiv="refresh" content="0; url={target}">
  <link rel="canonical" href="{target}">
  <script>window.location.replace("{target}" + window.location.search + window.location.hash);</script>
</head>
<body>
  <p>Redirecting to <a href="{target}">{target}</a>&hellip;</p>
</body>
</html>
"""


def versions_page(component, versions, latest):
    items = []
    for version in versions:
        label = html.escape(version)
        suffix = " (latest)" if version == latest else ""
        items.append(f'    <li><a href="{label}/">{label}</a>{suffix}</li>')
    title = html.escape(f"{component} documentation versions")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{title}</title>
</head>
<body>
  <h1>{title}</h1>
  <ul>
{chr(10).join(items)}
  </ul>
</body>
</html>
"""


def update_site(site_dir, docs_dir, version, component):
    copy_docs(docs_dir, site_dir / version)

    versions = sort_versions_descending(
        p.name for p in site_dir.iterdir() if p.is_dir() and parse_semver(p.name)
    )
    latest = pick_latest(versions)
    copy_docs(site_dir / latest, site_dir / "latest")

    (site_dir / ".nojekyll").touch()
    (site_dir / "index.html").write_text(redirect_page("latest/", f"{component} documentation"), encoding="utf-8")
    (site_dir / "versions.html").write_text(versions_page(component, versions, latest), encoding="utf-8")
    (site_dir / "versions.json").write_text(
        json.dumps({"component": component, "latest": latest, "versions": versions}, indent=2) + "\n",
        encoding="utf-8",
    )
    return versions, latest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs-dir", required=True, type=Path, help="Generated HTML documentation (contains index.html)")
    parser.add_argument("--component", required=True, help="Component name, used in page titles")
    parser.add_argument("--repository", help="GitHub repository to publish to, e.g. carbonengine/scheduler")
    parser.add_argument("--remote-url", help="Git URL to publish to; overrides --repository (useful for local testing)")
    parser.add_argument("--branch", default="gh-pages", help="Branch GitHub Pages is served from (default: gh-pages)")
    parser.add_argument("--version", default="", help="Version to publish as. Defaults to the tag in --ref-name")
    parser.add_argument("--ref-name", default="", help="Git ref the build ran on, e.g. v1.6.0 or refs/tags/v1.6.0")
    parser.add_argument("--work-dir", type=Path, help="Where to check out the pages branch (default: a temp dir)")
    parser.add_argument("--dry-run", action="store_true", help="Prepare and commit the pages branch, but do not push")
    args = parser.parse_args(argv)

    if not (args.docs_dir / "index.html").is_file():
        raise SystemExit(f"error: {args.docs_dir} does not contain an index.html; were the docs generated?")
    if not (args.remote_url or args.repository):
        raise SystemExit("error: one of --repository or --remote-url is required")

    version = resolve_version(args.version, args.ref_name)
    remote_url = args.remote_url or f"https://github.com/{args.repository}.git"
    env = git_env(os.environ.get("GITHUB_TOKEN", ""))

    work_dir = args.work_dir or Path(tempfile.mkdtemp(prefix="gh-pages-"))
    if work_dir.exists() and any(work_dir.iterdir()):
        raise SystemExit(f"error: work dir {work_dir} is not empty")

    print(f"Publishing {args.component} documentation {version} to {remote_url} ({args.branch})", flush=True)
    checkout_pages_branch(remote_url, args.branch, work_dir, env)
    versions, latest = update_site(work_dir, args.docs_dir, version, args.component)
    print(f"Published versions: {', '.join(versions)}; latest: {latest}", flush=True)

    git(["add", "--all"], cwd=work_dir, env=env)
    if not git(["status", "--porcelain"], cwd=work_dir, env=env, capture=True).stdout.strip():
        print("Nothing changed, the pages branch is already up to date.")
        return 0

    git(
        [
            "-c", f"user.name={os.environ.get('GIT_AUTHOR_NAME', 'Carbon Documentation Publisher')}",
            "-c", f"user.email={os.environ.get('GIT_AUTHOR_EMAIL', 'noreply@github.com')}",
            "commit", "--quiet", "-m", f"Publish {args.component} documentation {version}",
        ],
        cwd=work_dir,
        env=env,
    )

    if args.dry_run:
        print(f"Dry run: not pushing. The prepared pages branch is in {work_dir}")
        return 0

    git(["push", "origin", f"HEAD:refs/heads/{args.branch}"], cwd=work_dir, env=env)
    print(f"##teamcity[buildStatus text='Published {args.component} docs {version} (latest: {latest})']", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
