"""List your GitHub projects, the latest changes first."""
import json
import os
import urllib.request

request = urllib.request.Request(
    "https://api.github.com/user/repos?sort=pushed&per_page=30",
    headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json",
             "User-Agent": "oprun-repos/1"})
with urllib.request.urlopen(request, timeout=30) as reply:
    repos = json.load(reply)
for repo in repos:
    print("%s  %s%s" % (repo["pushed_at"][:10], repo["full_name"], "  (private)" if repo["private"] else ""))
print("%d projects" % len(repos))
