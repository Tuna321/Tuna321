#!/usr/bin/env python3
"""Generate the 321 profile activity card using only publicly displayed GitHub
contributions and public repository metadata. No third-party services or tracking.
The public contribution HTML is not a stable API: fail without overwriting the
last good card if GitHub changes its markup or the request fails.
"""
import datetime as dt
import html
import json
import os
import re
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

USER = "Tuna321"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "activity.svg"

def fetch(url, api=False):
    headers = {"User-Agent": "Tuna321-profile-artwork/1.0"}
    if api:
        headers["Accept"] = "application/vnd.github+json"
        token = os.environ.get("GH_TOKEN")
        if token:
            headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read().decode("utf-8")

class Calendar(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells, self.tips = {}, {}
        self.target = None
        self.tip_text = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and all(k in a for k in ("data-date", "data-level", "id")):
            date = dt.date.fromisoformat(a["data-date"])
            level = int(a["data-level"])
            if 0 <= level <= 4:
                self.cells[a["id"]] = (date, level)
        if tag == "tool-tip" and a.get("for"):
            self.target = a["for"]
            self.tip_text = []
    def handle_data(self, data):
        if self.target:
            self.tip_text.append(data)
    def handle_endtag(self, tag):
        if tag == "tool-tip" and self.target:
            value = "".join(self.tip_text).strip()
            match = re.match(r"^([\d,]+|No)\s+contributions?\b", value, re.I)
            if match:
                self.tips[self.target] = 0 if match.group(1).lower() == "no" else int(match.group(1).replace(",", ""))
            self.target = None

def load():
    parser = Calendar()
    parser.feed(fetch(f"https://github.com/users/{USER}/contributions"))
    today = dt.datetime.now(dt.timezone.utc).date()
    days = {date: (level, parser.tips.get(key)) for key, (date, level) in parser.cells.items() if date <= today}
    if len(days) < 300:
        raise RuntimeError("Contribution calendar incomplete; refusing to overwrite existing artwork.")
    profile = json.loads(fetch(f"https://api.github.com/users/{USER}", api=True))
    repositories = []
    page = 1
    while True:
        batch = json.loads(fetch(f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}", api=True))
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected repositories response.")
        repositories.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    if len(repositories) != profile["public_repos"]:
        raise RuntimeError("Public repository counts inconsistent; retain previous artwork.")
    stars = sum(r["stargazers_count"] for r in repositories)
    return days, len(repositories), stars

def render(days, repos, stars):
    start, end = min(days), max(days)
    sunday = start - dt.timedelta(days=(start.weekday() + 1) % 7)
    weeks = (end - sunday).days // 7 + 1
    if weeks > 55 or weeks < 48:
        raise RuntimeError("Unexpected calendar width.")
    counts = [v[1] for v in days.values()]
    if all(n is not None for n in counts):
        first_label, first_value = "CONTRIBUTIONS", sum(counts)
    else:
        first_label, first_value = "ACTIVE DAYS", sum(level > 0 for level, _ in days.values())
    colors = ["#232741", "#303c84", "#4664d9", "#6baffb", "#b5eaff"]
    step = 20
    left = (1200 - weeks * step) // 2
    top = 179
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="350" viewBox="0 0 1200 350" role="img" aria-labelledby="title">',
        '<title id="title">Public GitHub activity and repository statistics</title>',
        '<defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#171a2e"/><stop offset="1" stop-color="#0b0e19"/></linearGradient>',
        '<linearGradient id="scan"><stop stop-color="#a8dfff" stop-opacity="0"/><stop offset=".5" stop-color="#a8dfff" stop-opacity=".18"/><stop offset="1" stop-color="#a8dfff" stop-opacity="0"/></linearGradient>',
        '<clipPath id="graph"><rect x="0" y="179" width="1200" height="118"/></clipPath>',
        '<style>.scan{animation:sweep 9s ease-in-out 2;transform:translateX(-150px)}@keyframes sweep{0%,25%{transform:translateX(-150px)}75%,100%{transform:translateX(1300px)}}@media(prefers-reduced-motion:reduce){.scan{animation:none;opacity:0}}</style></defs>',
        '<rect x=".5" y=".5" width="1199" height="349" rx="14" fill="url(#bg)" stroke="#353c5c"/>',
        '<text x="55" y="35" font-family="Consolas,monospace" font-size="18" font-weight="700" letter-spacing="2" fill="#78caff">03 / ACTIVITY</text>',
        '<path d="M55 144H1145" stroke="#3b476e" stroke-opacity=".55"/>',
    ]
    for x, label, value in [(55, first_label, first_value), (470, "PUBLIC REPOS", repos), (855, "TOTAL STARS", stars)]:
        parts.append(f'<text x="{x}" y="81" font-family="Consolas,monospace" font-size="14" letter-spacing="1.2" fill="#a8b4d2">{label}</text>')
        parts.append(f'<text x="{x}" y="124" font-family="Arial Black,Arial,sans-serif" font-size="40" font-weight="800" fill="#e8edff">{value:,}</text>')
    month = None
    for i in range(weeks):
        week = sunday + dt.timedelta(weeks=i)
        month_date = max(week, start)
        if month_date.month != month:
            month = month_date.month
            if i < weeks - 1:
                parts.append(f'<text x="{left+i*step}" y="168" font-family="Arial,sans-serif" font-size="13" fill="#a7b1cb">{month_date:%b}</text>')
    for date, (level, count) in sorted(days.items()):
        offset = (date - sunday).days
        x = left + offset // 7 * step
        y = top + offset % 7 * 17
        label = f"{date.isoformat()}: {count} contributions" if count is not None else f"{date.isoformat()}: activity level {level}"
        parts.append(f'<rect x="{x}" y="{y}" width="16" height="14" rx="2" fill="{colors[level]}"><title>{html.escape(label)}</title></rect>')
    parts.append('<g clip-path="url(#graph)" pointer-events="none"><rect class="scan" x="0" y="179" width="105" height="118" fill="url(#scan)"/></g>')
    parts.append(f'<text x="{left}" y="327" font-family="Arial,sans-serif" font-size="13" fill="#a7b1cb">{start:%d %b %Y} – {end:%d %b %Y}</text>')
    parts.append('<text x="925" y="327" font-family="Arial,sans-serif" font-size="12" fill="#a7b1cb">Less</text>')
    for i, color in enumerate(colors):
        parts.append(f'<rect x="{961+i*23}" y="315" width="17" height="14" rx="2" fill="{color}"/>')
    parts.append('<text x="1082" y="327" font-family="Arial,sans-serif" font-size="12" fill="#a7b1cb">More</text></svg>')
    print(f"Calendar: {len(days)} days, {first_label.lower()}: {first_value}, public repos: {repos}, total stars: {stars}")
    return "\n".join(parts) + "\n"

if __name__ == "__main__":
    data = render(*load())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".tmp")
    temp.write_text(data, encoding="utf-8", newline="\n")
    temp.replace(OUT)
