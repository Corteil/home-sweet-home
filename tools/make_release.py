#!/usr/bin/env python3
"""Make a release: the compiled app, alone on the `release` branch, with a tag.

    python3 tools/make_release.py 0.2.0             # build and check: nothing is committed
    python3 tools/make_release.py 0.2.0 --commit    # and commit it to `release`, tagged v0.2.0, here only
    python3 tools/make_release.py 0.2.0 --push      # push that branch and tag

The badge's app store installs what a GitHub release's tag points at, so the compiled files
have to be committed there; main stays source. Commit first, try build/home_sweet_home on a
badge, then push. The GitHub release itself, with its notes, is made afterwards with gh.
It takes the mpy-cross of the badge's MicroPython (1.28), from MPY_CROSS or the path."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILT = os.path.join(REPO, "build", "home_sweet_home")
TREE = os.path.join(REPO, "build", "release")
BRANCH = "release"
FILES = {"__init__.py", "app.py", "clock.mpy", "home.mpy", "model.mpy", "metadata.json", "tildagon.toml", "LICENSE"}


def git(*args, cwd=REPO, check=True):
    r = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit("git %s: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout.strip()


def build(v):
    with open(REPO + "/metadata.json") as f:
        says = {json.load(f)["version"]}
    with open(REPO + "/tildagon.toml") as f:
        says.add(re.search(r'^version = "(.*)"', f.read(), re.M).group(1))
    if says != {v}:
        sys.exit("metadata.json and tildagon.toml say %s, not %s" % (" and ".join(sorted(says)), v))
    subprocess.run([sys.executable, REPO + "/tools/build.py", "--small"], check=True)
    if set(os.listdir(BUILT)) != FILES:
        sys.exit("not the files expected: %s" % sorted(set(os.listdir(BUILT)) ^ FILES))


def commit(v):
    tag = "v" + v
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main" or git("status", "--porcelain"):
        sys.exit("release from main, with everything committed")
    if git("tag", "-l", tag):
        sys.exit("the tag %s is there already" % tag)
    src = git("rev-parse", "--short", "HEAD")
    if os.path.exists(TREE):
        git("worktree", "remove", "--force", TREE)
    git("fetch", "-q", "origin")
    if git("ls-remote", "--heads", "origin", BRANCH):
        git("worktree", "add", "-B", BRANCH, TREE, "origin/" + BRANCH)
    elif git("branch", "--list", BRANCH):
        git("worktree", "add", TREE, BRANCH)
    else:
        git("worktree", "add", "--detach", TREE)
        git("checkout", "--orphan", BRANCH, cwd=TREE)
    git("rm", "-rfq", "--ignore-unmatch", ".", cwd=TREE)
    for n in FILES:
        shutil.copy(os.path.join(BUILT, n), TREE)
    git("add", "-A", cwd=TREE)
    if set(git("ls-files", cwd=TREE).split("\n")) != FILES:
        sys.exit("the release branch doesn't hold just the app")
    git("commit", "-q", "-m", "Home Sweet Home %s (compiled from main %s)\n\nWhat the app store installs, made by "
        "tools/make_release.py." % (v, src), cwd=TREE)
    git("tag", "-a", tag, "-m", "Home Sweet Home " + v, cwd=TREE)
    print("%s, on %s here only: %s" % (tag, BRANCH, git("rev-parse", "--short", "HEAD", cwd=TREE)))


def push(v):
    if not git("tag", "-l", "v" + v):
        sys.exit("--commit first")
    git("push", "-q", "origin", BRANCH, "v" + v)
    print("pushed %s and v%s" % (BRANCH, v))


ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
ap.add_argument("version")
ap.add_argument("--commit", action="store_true")
ap.add_argument("--push", action="store_true")
a = ap.parse_args()
if a.push:
    push(a.version)         # what was committed and tried, not a new build
else:
    build(a.version)
    if a.commit:
        commit(a.version)
