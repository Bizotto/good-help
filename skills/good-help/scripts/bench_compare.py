#!/usr/bin/env python3
"""Compare two benchmark runs and fail on regressions.

Reads (auto-detected):
  - generic JSON list: [{"name": ..., "value": ..., "unit": ...}]
    (the github-action-benchmark "customSmallerIsBetter" format)
  - pytest-benchmark JSON (--benchmark-json)
  - vitest bench JSON (--outputJson)
  - Go `go test -bench` text output (median across -count runs)
  - Rust/libtest "bencher" text output (`test x ... bench: 1,234 ns/iter`)

Usage:
  bench_compare.py BASE HEAD [--threshold 10] [--higher-is-better] [--markdown out.md]

Exit codes: 0 no regression, 1 regression above threshold, 2 bad input.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

GO_LINE = re.compile(r"^(Benchmark\S+?)(?:-\d+)?\s+\d+\s+([\d.]+)\s+(ns/op|ms/op|s/op)")
BENCHER_LINE = re.compile(r"^test\s+(\S+)\s+\.\.\.\s+bench:\s+([\d,.]+)\s+(\w+)/iter")


def _from_generic(data: list) -> dict[str, tuple[float, str]]:
    out = {}
    for item in data:
        if isinstance(item, dict) and "name" in item and "value" in item:
            out[str(item["name"])] = (float(item["value"]), str(item.get("unit", "")))
    return out


def _from_pytest_benchmark(data: dict) -> dict[str, tuple[float, str]]:
    out = {}
    for bench in data.get("benchmarks", []):
        stats = bench.get("stats", {})
        value = stats.get("median", stats.get("mean"))
        if value is not None:
            out[bench.get("fullname") or bench["name"]] = (float(value), "s")
    return out


def _from_vitest(data: dict) -> dict[str, tuple[float, str]]:
    out = {}
    for file in data.get("files", []):
        for group in file.get("groups", []):
            prefix = group.get("fullName", "")
            for bench in group.get("benchmarks", []):
                value = bench.get("median", bench.get("mean"))
                if value is not None:
                    name = f"{prefix} > {bench['name']}" if prefix else bench["name"]
                    out[name] = (float(value), "ms")
    return out


def _from_text(text: str) -> dict[str, tuple[float, str]]:
    samples: dict[str, list[float]] = {}
    units: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        match = GO_LINE.match(line) or BENCHER_LINE.match(line)
        if match:
            name, value, unit = match.groups()
            samples.setdefault(name, []).append(float(value.replace(",", "")))
            units[name] = unit.replace("/op", "")
    return {name: (statistics.median(vals), units[name]) for name, vals in samples.items()}


def load(path: Path) -> dict[str, tuple[float, str]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        return _from_text(text)
    if isinstance(data, list):
        return _from_generic(data)
    if isinstance(data, dict):
        if "benchmarks" in data:
            return _from_pytest_benchmark(data)
        if "files" in data:
            return _from_vitest(data)
    raise ValueError(f"{path}: unrecognised benchmark format")


def compare(base: dict, head: dict, threshold: float, higher_is_better: bool) -> tuple[list[dict], bool]:
    rows = []
    regressed = False
    for name in sorted(set(base) | set(head)):
        row = {"name": name, "base": None, "head": None, "unit": "", "delta_pct": None, "status": ""}
        if name in base:
            row["base"], row["unit"] = base[name]
        if name in head:
            row["head"], row["unit"] = head[name]
        if row["base"] is None:
            row["status"] = "new"
        elif row["head"] is None:
            row["status"] = "removed"
        elif row["base"] == 0:
            row["status"] = "ok"
        else:
            delta = (row["head"] - row["base"]) / row["base"] * 100
            row["delta_pct"] = delta
            worse = -delta if higher_is_better else delta
            if worse > threshold:
                row["status"] = "REGRESSION"
                regressed = True
            elif worse < -threshold:
                row["status"] = "improved"
            else:
                row["status"] = "ok"
        rows.append(row)
    return rows, regressed


def _fmt(value: float | None, unit: str) -> str:
    if value is None:
        return "-"
    return f"{value:.4g} {unit}".strip()


def to_markdown(rows: list[dict], threshold: float, regressed: bool, higher_is_better: bool) -> str:
    direction = "higher is better" if higher_is_better else "lower is better"
    head = "Benchmark regression detected" if regressed else "No benchmark regression"
    lines = [
        f"### {head}",
        "",
        f"Threshold: {threshold:g}% ({direction}). Base and head ran on the same runner.",
        "",
        "| Benchmark | Base | Head | Delta | Status |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for r in rows:
        delta = "-" if r["delta_pct"] is None else f"{r['delta_pct']:+.1f}%"
        status = f"**{r['status']}**" if r["status"] == "REGRESSION" else r["status"]
        lines.append(
            f"| `{r['name']}` | {_fmt(r['base'], r['unit'])} | {_fmt(r['head'], r['unit'])} | {delta} | {status} |"
        )
    if not rows:
        lines.append("| (no benchmarks found) | | | | |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare two benchmark result files.")
    parser.add_argument("base", type=Path)
    parser.add_argument("head", type=Path)
    parser.add_argument("--threshold", type=float, default=10.0, help="percent change that counts as regression")
    parser.add_argument("--higher-is-better", action="store_true", help="for throughput or scores")
    parser.add_argument("--markdown", type=Path, help="write a Markdown report here")
    parser.add_argument("--no-fail", action="store_true", help="always exit 0")
    args = parser.parse_args(argv)

    try:
        base = load(args.base) if args.base.exists() else {}
        head = load(args.head)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rows, regressed = compare(base, head, args.threshold, args.higher_is_better)
    report = to_markdown(rows, args.threshold, regressed, args.higher_is_better)
    print(report)
    if args.markdown:
        args.markdown.write_text(report, encoding="utf-8")
    return 1 if regressed and not args.no_fail else 0


if __name__ == "__main__":
    sys.exit(main())
