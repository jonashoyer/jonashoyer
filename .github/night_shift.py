"""Render 30-day and lifetime WakaTime activity."""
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
    h, m = divmod(minutes(seconds), 60)
    return f"{h:,}h {m:02}m" if h else f"{m}m"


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


def count(data, key):
    value = data.get(key)
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError(f"Invalid count for {key}")
    return value


def compact_tokens(tokens):
    for scale, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (10**3, "K")):
        if tokens >= scale:
            return f"{tokens / scale:.1f}{suffix}"
    return str(tokens)


def metrics(data):
    sessions = count(data, "ai_sessions")
    prompts = count(data, "ai_prompt_events_total")
    inputs = count(data, "ai_input_tokens")
    outputs = count(data, "ai_output_tokens")
    return [
        f"{sessions:,}" if sessions is not None else "—",
        f"{prompts:,}" if prompts is not None else "—",
        compact_tokens(inputs + outputs) if None not in (inputs, outputs) else "—",
        duration(data["total_seconds"]),
    ]


def board(month, lifetime):
    parts = ['''<rect y="288" width="1200" height="170" fill="#041225"/>
<g font-family="ui-monospace, Menlo, Consolas, monospace" text-anchor="middle">
<path d="M42 359v58" stroke="#28577f" stroke-width="3"/>
<path d="M243 389H1162" stroke="#15314e" stroke-width="1"/>''']
    columns = [354, 580, 797, 1040]
    labels = ["AI sessions", "Prompts", "Tokens", "Coding time"]
    for x, label in zip(columns, labels, strict=True):
        parts.append(f'<text x="{x}" y="323" font-size="25" fill="#94badc">{label}</text>')
    for y, label, color, values in [
        (370, "Last 30d", "#88e1ff", month),
        (429, "Lifetime", "#ffda8d", lifetime),
    ]:
        parts.append(f'<circle cx="42" cy="{y-11}" r="8" fill="#041225" stroke="{color}" stroke-width="4"/>')
        parts.append(f'<text x="67" y="{y}" text-anchor="start" font-size="30" fill="{color}">{label}</text>')
        for x, value in zip(columns, values, strict=True):
            parts.append(f'<text x="{x}" y="{y}" font-size="33" font-weight="600" fill="#e1efff">{value}</text>')
    parts.append("</g>")
    return "\n".join(parts)


def render_scene(editors):
    template = (HERE / "scene.svg.in").read_text()
    pieces = template.split("WINDOW_COLOR")
    colors = window_colors(editors, len(pieces) - 1)
    return pieces[0] + "".join(c + p for c, p in zip(colors, pieces[1:], strict=True))


def render(month, lifetime):
    scene = render_scene(month["editors"])
    result = scene.replace("<!-- stats -->", board(metrics(month), metrics(lifetime)))
    ElementTree.fromstring(result)
    return result


if __name__ == "__main__":
    svg = render(stats("last_30_days"), stats("all_time"))
    (HERE.parent / "night-shift.svg").write_text(svg)
