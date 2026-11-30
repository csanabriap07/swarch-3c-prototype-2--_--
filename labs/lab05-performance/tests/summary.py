#!/usr/bin/env python3
"""Summarise JMeter JTL files for Lab 5 and build the required charts.

Usage:
    python tests/summary.py

It reads every *.jtl under labs/lab05-performance/evidence/, groups by
phase (before/after) and active users, and writes:

    evidence/summary.csv
    evidence/summary.md
    evidence/summary.json
    evidence/charts/latency.svg
    evidence/charts/throughput.svg
    evidence/charts/errors.svg
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
EVIDENCE = LAB / "evidence" / "api"
CHARTS = EVIDENCE / "charts"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(p / 100 * len(ordered)) - 1))
    return ordered[index]


def read_jtl(path: Path) -> dict:
    elapsed: list[int] = []
    timestamps: list[int] = []
    errors = 0
    with path.open(newline="", encoding="utf-8", errors="replace") as handle:
        for row in csv.DictReader(handle):
            try:
                ms = int(row["elapsed"])
                ts = int(row["timeStamp"])
            except (KeyError, TypeError, ValueError):
                continue
            elapsed.append(ms)
            timestamps.append(ts)
            if str(row.get("success", "")).lower() != "true":
                errors += 1
    if not elapsed:
        return {"samples": 0}
    window = max(ts + ms for ts, ms in zip(timestamps, elapsed)) - min(timestamps)
    seconds = max(window, 1) / 1000
    return {
        "samples": len(elapsed),
        "errors": errors,
        "error_pct": 100 * errors / len(elapsed),
        "avg_ms": statistics.fmean(elapsed),
        "p50_ms": percentile(elapsed, 50),
        "p90_ms": percentile(elapsed, 90),
        "p95_ms": percentile(elapsed, 95),
        "p99_ms": percentile(elapsed, 99),
        "throughput_rps": len(elapsed) / seconds,
        "duration_s": seconds,
    }


def level_from_name(name: str) -> tuple[str, int | None]:
    match = re.match(r"^(before|after)-([0-9]+)(?:-run[0-9]+)?$", name)
    if match:
        return match.group(1), int(match.group(2))
    return "", None


def median_metrics(rows: list[dict]) -> dict:
    keys = ["samples", "errors", "error_pct", "avg_ms", "p50_ms", "p90_ms", "p95_ms", "p99_ms", "throughput_rps", "duration_s"]
    return {key: statistics.median([row[key] for row in rows]) for key in keys}


def esc(text: object) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def line_chart(path: Path, title: str, y_label: str, points: dict[str, dict[int, float]]) -> None:
    width, height = 760, 430
    left, right, top, bottom = 80, 30, 55, 70
    plot_w, plot_h = width - left - right, height - top - bottom
    x_values = sorted({x for series in points.values() for x in series})
    y_max = max([v for series in points.values() for v in series.values()] + [1.0]) * 1.15
    colors = {"before": "#c0392b", "after": "#1f8a5b"}
    names = {"before": "Antes", "after": "Despues"}

    def x_pos(i: int) -> float:
        return left + (plot_w * i / max(len(x_values) - 1, 1)) if len(x_values) > 1 else left + plot_w / 2

    def y_pos(value: float) -> float:
        return top + plot_h - (value / y_max * plot_h)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2}" y="28" text-anchor="middle" font-family="Segoe UI, Arial" font-size="18" font-weight="bold">{esc(title)}</text>',
    ]
    for i in range(6):
        value = y_max * i / 5
        y = y_pos(value)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#e6e6e6"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-family="Segoe UI, Arial" font-size="11" fill="#555">{value:,.1f}</text>')
    parts.append(f'<line x1="{left}" y1="{top+plot_h}" x2="{left+plot_w}" y2="{top+plot_h}" stroke="#333"/>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+plot_h}" stroke="#333"/>')
    for i, x in enumerate(x_values):
        xp = x_pos(i)
        parts.append(f'<line x1="{xp:.1f}" y1="{top+plot_h}" x2="{xp:.1f}" y2="{top+plot_h+5}" stroke="#333"/>')
        parts.append(f'<text x="{xp:.1f}" y="{top+plot_h+22}" text-anchor="middle" font-family="Segoe UI, Arial" font-size="12">{x}</text>')
    parts.append(f'<text x="{left+plot_w/2}" y="{height-18}" text-anchor="middle" font-family="Segoe UI, Arial" font-size="13">Usuarios activos (hilos)</text>')
    parts.append(f'<text x="20" y="{top+plot_h/2}" text-anchor="middle" transform="rotate(-90 20 {top+plot_h/2})" font-family="Segoe UI, Arial" font-size="13">{esc(y_label)}</text>')

    legend_x = left + 10
    for phase in ("before", "after"):
        if phase not in points:
            continue
        series = points[phase]
        xs = [x_pos(x_values.index(x)) for x in x_values if x in series]
        ys = [y_pos(series[x]) for x in x_values if x in series]
        if xs:
            point_text = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
            parts.append(f'<polyline fill="none" stroke="{colors[phase]}" stroke-width="2.5" points="{point_text}"/>')
            for x, y in zip(xs, ys):
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{colors[phase]}"/>')
        parts.append(f'<line x1="{legend_x}" y1="{top+12}" x2="{legend_x+24}" y2="{top+12}" stroke="{colors[phase]}" stroke-width="3"/>')
        parts.append(f'<text x="{legend_x+30}" y="{top+16}" font-family="Segoe UI, Arial" font-size="12">{names[phase]}</text>')
        legend_x += 100
    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")


def main() -> None:
    rows: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for jtl in sorted(EVIDENCE.rglob("*.jtl")):
        phase, users = level_from_name(jtl.stem)
        if users is None:
            continue
        data = read_jtl(jtl)
        if data["samples"]:
            rows[(phase, users)].append(data)

    if not rows:
        raise SystemExit(f"No hay JTL validos en {EVIDENCE}. Ejecuta antes run.ps1.")

    summary = []
    for (phase, users), runs in sorted(rows.items(), key=lambda item: (item[0][0], item[0][1])):
        metrics = median_metrics(runs)
        summary.append({"phase": phase, "users": users, "runs": len(runs), **metrics})

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    CHARTS.mkdir(parents=True, exist_ok=True)
    fields = ["phase", "users", "runs", "samples", "errors", "avg_ms", "p50_ms", "p90_ms", "p95_ms", "p99_ms", "throughput_rps", "error_pct", "duration_s"]
    with (EVIDENCE / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary)
    (EVIDENCE / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    lines = [
        "| Fase | Usuarios | Corridas | Muestras | Avg (ms) | p95 (ms) | Throughput (req/s) | Errores (%) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary:
        lines.append(
            f"| {row['phase']} | {row['users']} | {row['runs']} | {row['samples']:.0f} | "
            f"{row['avg_ms']:.1f} | {row['p95_ms']:.1f} | {row['throughput_rps']:.1f} | {row['error_pct']:.2f} |"
        )

    by_user: dict[int, dict[str, dict]] = defaultdict(dict)
    for row in summary:
        by_user[row["users"]][row["phase"]] = row
    comparable = [u for u, phases in sorted(by_user.items()) if {"before", "after"} <= set(phases)]
    if comparable:
        lines += [
            "",
            "## Comparacion after vs before",
            "",
            "| Usuarios | p95 antes (ms) | p95 despues (ms) | Delta p95 | Throughput antes | Throughput despues | Delta throughput | Error antes | Error despues |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for users in comparable:
            before, after = by_user[users]["before"], by_user[users]["after"]
            d_p95 = (after["p95_ms"] - before["p95_ms"]) / before["p95_ms"] * 100 if before["p95_ms"] else 0.0
            d_tp = (after["throughput_rps"] - before["throughput_rps"]) / before["throughput_rps"] * 100 if before["throughput_rps"] else 0.0
            lines.append(
                f"| {users} | {before['p95_ms']:.1f} | {after['p95_ms']:.1f} | {d_p95:+.1f}% | "
                f"{before['throughput_rps']:.1f} | {after['throughput_rps']:.1f} | {d_tp:+.1f}% | "
                f"{before['error_pct']:.2f}% | {after['error_pct']:.2f}% |"
            )
    (EVIDENCE / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    latency = defaultdict(dict)
    throughput = defaultdict(dict)
    errors = defaultdict(dict)
    for row in summary:
        latency[row["phase"]][row["users"]] = row["p95_ms"]
        throughput[row["phase"]][row["users"]] = row["throughput_rps"]
        errors[row["phase"]][row["users"]] = row["error_pct"]
    line_chart(CHARTS / "latency.svg", "Latencia p95 vs usuarios activos", "p95 (ms)", latency)
    line_chart(CHARTS / "throughput.svg", "Throughput vs usuarios activos", "req/s", throughput)
    line_chart(CHARTS / "errors.svg", "Tasa de error vs usuarios activos", "error (%)", errors)

    print((EVIDENCE / "summary.md").read_text(encoding="utf-8"))
    print(f"Graficas en {CHARTS}")


if __name__ == "__main__":
    main()
