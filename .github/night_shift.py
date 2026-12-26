"""Render provider usage and WakaTime coding time."""
from datetime import date
import json
import math
import os
from pathlib import Path
import random
import time
from urllib.request import Request, urlopen
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent


def stats(period):
    request = Request(
        f"https://wakatime.com/api/v1/users/current/stats/{period}",
        headers={"Authorization": "Bearer " + os.environ["WAKATIME_API_KEY"]},
    )
    for attempt in range(3):
        if attempt:
            time.sleep(10)
        with urlopen(request, timeout=30) as response:
            if response.status == 202:
                continue
            data = json.load(response)["data"]
            if data.get("is_up_to_date", True):
                return data
    raise RuntimeError(f"{period} stats still calculating. Keeping previous banner.")


def minutes(seconds):
    if not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Invalid tracked time")
    return int(seconds // 60)


def duration(seconds):
    tracked = minutes(seconds)
    return f"{(tracked+30)//60:,}h" if tracked >= 60 else f"{tracked}m"


def window_colors(editors, count):
    palette = {"codex vscode": "#ffda8d", "claude code": "#ff856f", "vs code": "#87edfa"}
    times = {}
    for editor in editors:
        color = palette.get(editor["name"].casefold(), "#c3cbde")
        seconds = editor["total_seconds"]
        minutes(seconds)
        times[color] = times.get(color, 0) + seconds
    total = sum(times.values())
    if not total:
        return ["#205582"] * count
    quotas = {c: count * t / total for c, t in times.items()}
    counts = {c: int(q) for c, q in quotas.items()}
    remainder = count - sum(counts.values())
    for c in sorted(quotas, key=lambda c: quotas[c] - counts[c], reverse=True)[:remainder]:
        counts[c] += 1
    windows = [c for c in sorted(counts) for _ in range(counts[c])]
    random.Random(14).shuffle(windows)
    return windows


def compact_tokens(tokens):
    for scale, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (10**3, "K")):
        if tokens >= scale:
            return f"{tokens / scale:.1f}{suffix}"
    return str(tokens)


def render_scene(editors):
    template = (HERE / "scene.svg.in").read_text()
    pieces = template.split("WINDOW_COLOR")
    colors = window_colors(editors, len(pieces) - 1)
    return pieces[0] + "".join(c + p for c, p in zip(colors, pieces[1:], strict=True))


def board(totals, month, lifetime):
    since = date.fromisoformat(totals["since"])
    through = date.fromisoformat(totals["through"])
    if since > through:
        raise ValueError("Invalid date range")
    parts = ["""<rect y="288" width="1200" height="190" fill="#041225"/>
<g font-family="ui-monospace, Menlo, Consolas, monospace" text-anchor="end">
<path d="M32 376v63" stroke="#28577f" stroke-width="3"/>
<path d="M222 407H925M968 407H1170M946 310V460" stroke="#183753" stroke-width="2"/>"""]
    positions = (406, 627, 905, 1150)
    headers = ("Sessions", "Tokens", "Est. API value", "Coding time")
    for x, label in zip(positions, headers, strict=True):
        parts.append(f'<text x="{x}" y="333" font-size="28" fill="#94badc">{label}</text>')
    for y, label, color, ink, key, tracked in [
        (376, "Last 30d", "#88e1ff", "#eef6ff", "month", month),
        (439, "Lifetime", "#ffda8d", "#bcd4ea", "history", lifetime),
    ]:
        numbers = totals[key]
        if len(numbers) != 3 or not all(type(v) is int and v >= 0 for v in numbers):
            raise ValueError("Expected three nonnegative integers")
        sessions, tokens, dollars = numbers
        values = (f"{sessions:,}", compact_tokens(tokens), f"${dollars:,}", duration(tracked["total_seconds"]))
        parts.append(f'<circle cx="32" cy="{y}" r="8" fill="#041225" stroke="{color}" stroke-width="4"/>')
        parts.append(f'<text x="56" y="{y+10}" text-anchor="start" font-size="29" fill="{color}">{label}</text>')
        for x, value in zip(positions, values, strict=True):
            parts.append(f'<text x="{x}" y="{y+13}" font-size="40" font-weight="600" fill="{ink}">{value}</text>')
    parts.append("</g>")
    return "\n".join(parts)


def render(totals, month, lifetime):
    scene = render_scene(month["editors"])
    result = scene.replace("<!-- stats -->", board(totals, month, lifetime))
    ElementTree.fromstring(result)
    return result


if __name__ == "__main__":
    svg = render(json.loads(os.environ["PROFILE_TOTALS"]), stats("last_30_days"), stats("all_time"))
    (HERE.parent / "night-shift.svg").write_text(svg)
