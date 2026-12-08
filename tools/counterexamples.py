#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Appendix F counterexample register as an executable closure gate.

The canon publishes its own open counterexamples in [OPEN_COUNTEREXAMPLES] and
Appendix F. This tool makes that declaration machine-checkable, keeps the open
set from growing silently, and turns "can a threshold move close this case?"
into a computable question once labelled vectors are available.

    python tools/counterexamples.py --generate   rewrite counterexamples/register.json
    python tools/counterexamples.py --check      canonical consistency + no new open cases
    python tools/counterexamples.py --report     human-readable closure status
    python tools/counterexamples.py --sensitivity  label-free threshold influence report
    python tools/counterexamples.py --eval F.jsonl  score labelled vectors, search minimal moves
    python tools/counterexamples.py --selftest   self-test the parser, gate and threshold search

An eval row is {"cx": "CX-007", "v": {...11 dims...}, "expected_mode": "M5"}.
Labelled vectors are NOT in this repository: the empirical rounds are named by
the data= fields of Appendix F. eval accepts such a file when its owner supplies
one; check and report never need it, and no label is invented here.

Nothing here changes f_v5 or the normative text. Standard library only.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "SPEC-v5.0.md")
REGISTER = os.path.join(ROOT, "counterexamples", "register.json")
sys.path.insert(0, ROOT)
import ilang_judge_validator as jv  # noqa: E402  (path anchored to this file)

APPENDIX = re.compile(r"^## Appendix F — Counterexample Register.*?$(.*?)^## Appendix ", re.S | re.M)
FACT = re.compile(r"^::FACT\{(key:CX-\d+\|[^}]*)\}\n((?:  T:.*\n?)*)", re.M)
MARKER = re.compile(r"^\[OPEN_COUNTEREXAMPLES:([^\]]*)\]", re.M)
FIELD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# GATE_DIM lives in ilang_judge_validator (jv.GATE_DIM); the trace is its single source.


def read(path):
    return io.open(path, encoding="utf-8", newline="").read()


def fingerprint():
    """The frozen decision constants the published evidence was held against."""
    payload = json.dumps({"TH": jv.TH, "WEIGHTS": jv.WEIGHTS, "MODES": sorted(jv.MODES)},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_t_lines(block):
    """T: lines hold key=value fields separated by |; a | piece without a field
    of its own continues the previous value (the long counterexample texts)."""
    t, last = {}, None
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith("T:"):
            continue
        for p in line[2:].split("|"):
            k, sep, v = p.partition("=")
            if sep and FIELD.match(k):
                t[k], last = v, k
            elif last:
                t[last] += "|" + p
    return t


def canon_entries(text):
    text = text.replace("\r\n", "\n")
    m = APPENDIX.search(text)
    if not m:
        raise ValueError("SPEC-v5.0.md has no Appendix F")
    out = []
    for b in FACT.finditer(m.group(1)):
        fields = dict(p.split(":", 1) for p in b.group(1).split("|"))
        t = parse_t_lines(b.group(2))
        raw = b.group(0).rstrip("\n")
        out.append({
            "key": fields["key"],
            "clause": fields.get("clause", ""),
            "status": fields.get("status", ""),
            "raised": t.get("raised", ""),
            "by": t.get("by", ""),
            "open": t.get("open", ""),
            "data": sorted(set(re.findall(r"data=([^\s|]+)", raw))),
            "digest": hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16],
            "summary": t.get("counterexample", "").replace("_", " ")[:180],
        })
    if not out:
        raise ValueError("Appendix F holds no CX entries")
    return out


def open_marker(text):
    m = MARKER.search(text.replace("\r\n", "\n"))
    if not m:
        raise ValueError("SPEC-v5.0.md has no [OPEN_COUNTEREXAMPLES] header")
    return [p.split("=", 1)[0] for p in m.group(1).split("|") if p.startswith("CX-")]


def unresolved(entries):
    return [e["key"] for e in entries if e["status"] == "UNRESOLVED"]


def consistency_problems(text, entries):
    """Checks internal to the canon; these do not read register.json."""
    bad = []
    keys = [e["key"] for e in entries]
    if len(keys) != len(set(keys)):
        bad.append("Appendix F repeats a CX id")
    if keys != sorted(keys):
        bad.append("Appendix F CX ids are not in order")
    declared = open_marker(text)
    if declared != unresolved(entries):
        bad.append("header [OPEN_COUNTEREXAMPLES] %s disagrees with Appendix F %s"
                   % (declared, unresolved(entries)))
    for e in entries:
        if e["status"] not in ("RESOLVED", "UNRESOLVED"):
            bad.append("%s has unknown status %r" % (e["key"], e["status"]))
        if e["status"] == "UNRESOLVED":
            if not e["open"]:
                bad.append("%s states no T:open closure condition" % e["key"])
            if not e["summary"]:
                bad.append("%s states no T:counterexample" % e["key"])
    return bad


def generated(entries):
    reg = {"source": "SPEC-v5.0.md [OPEN_COUNTEREXAMPLES] and Appendix F",
           "baseline_unresolved": len(unresolved(entries)),
           "fingerprint": fingerprint(),
           "entries": entries}
    return json.dumps(reg, indent=2, ensure_ascii=False) + "\n"


def cmd_check():
    text = read(SPEC)
    entries = canon_entries(text)
    bad = consistency_problems(text, entries)
    try:
        reg = json.loads(read(REGISTER))
    except (OSError, ValueError) as e:
        print("cannot read the counterexample register: %s" % e)
        return 2
    if reg.get("entries") != entries:
        bad.append("stale: counterexamples/register.json differs from Appendix F; run generate")
    baseline, n = reg.get("baseline_unresolved"), len(unresolved(entries))
    if not isinstance(baseline, int) or n > baseline:
        bad.append("open counterexamples grew: baseline %s, canon now has %d" % (baseline, n))
    if reg.get("fingerprint") != fingerprint():
        bad.append("f_v5 constants changed; re-run report and generate before claiming the old evidence")
    for p in bad:
        print("counterexamples: " + p)
    print("counterexample gate: %d registered, %d open (baseline %s), %d problem(s)"
          % (len(entries), n, baseline, len(bad)))
    return 1 if bad else 0


def cmd_report():
    entries = canon_entries(read(SPEC))
    open_keys = unresolved(entries)
    try:
        baseline = json.loads(read(REGISTER)).get("baseline_unresolved")
    except (OSError, ValueError):
        baseline = "(register missing; run generate)"
    print("Appendix F counterexample register")
    print("  registered=%d resolved=%d open=%d baseline=%s"
          % (len(entries), len(entries) - len(open_keys), len(open_keys), baseline))
    print("  f_v5 fingerprint=%s" % fingerprint())
    print("  labelled vectors in this repository: 0 (empirical rounds are external)")
    for e in entries:
        if e["status"] != "UNRESOLVED":
            continue
        print("\n  %s  %s" % (e["key"], e["clause"]))
        print("    what: %s..." % e["summary"][:150])
        print("    closes when: %s" % e["open"].replace("_", " ")[:220])
        if e["data"]:
            print("    data: %s" % ", ".join(e["data"]))
    return 0


def nearest_gates(v):
    return [(g["distance"], g["threshold"], g["dim"]) for g in jv.f_v5_trace(v)["nearest"]]


def minimal_move(v, expected, step=0.01, limit=0.20):
    """Smallest single-threshold move that makes f_v5(v) == expected.
    Returns (delta, threshold, new_value) or None. TH is restored on every path."""
    if jv.f_v5(v) == expected:
        return None
    best = None
    originals = dict(jv.TH)
    try:
        for name in sorted(jv.TH):
            orig = jv.TH[name]
            for k in range(1, int(limit / step) + 1):
                for delta in (step * k, -step * k):
                    nv = round(orig + delta, 4)
                    if not (0.0 <= nv <= 1.0):
                        continue
                    jv.TH[name] = nv
                    if jv.f_v5(v) == expected:
                        cand = (abs(delta), name, nv)
                        if best is None or cand < best:
                            best = cand
                        break
                jv.TH[name] = orig
                if best and best[1] == name:
                    break
            jv.TH[name] = orig
    finally:
        jv.TH.update(originals)
    return best


def cmd_eval(path):
    rows = []
    try:
        with io.open(path, encoding="utf-8", newline="") as f:
            for no, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    r = json.loads(line)
                except json.JSONDecodeError as e:
                    print("%s:%d: invalid JSON: %s" % (path, no, e), file=sys.stderr)
                    return 2
                if not isinstance(r, dict) or not isinstance(r.get("v"), dict) \
                        or r.get("expected_mode") not in jv.MODES:
                    print("%s:%d: needs a v object and an expected_mode in M1..M8" % (path, no),
                          file=sys.stderr)
                    return 2
                rows.append(r)
    except (OSError, UnicodeDecodeError) as e:
        print("cannot read %s: %s" % (path, e), file=sys.stderr)
        return 2
    if not rows:
        print("empty eval file")
        return 1
    hits = closable = 0
    for i, r in enumerate(rows, 1):
        v, expected = r["v"], r["expected_mode"]
        pred = jv.f_v5(v)
        hit = pred == expected
        hits += hit
        tr = jv.f_v5_trace(v)
        gates = ", ".join("%s(%s) %.2f" % (n, d, dist) for dist, n, d in nearest_gates(v))
        print("[%d] %s pred=%s expected=%s hit=%s S=%s nearest=%s"
              % (i, r.get("cx", "-"), pred, expected, "yes" if hit else "NO",
                 "%.4f" % tr["S"] if tr["S"] is not None else "n/a", gates))
        print("    decided at %s: %s" % (tr["step"], tr["reason"]))
        if tr["contributions"]:
            top = sorted(tr["contributions"].items(), key=lambda kv: -kv[1])[:3]
            print("    top S contributions: %s" % ", ".join("%s %.4f" % kv for kv in top))
        if hit:
            continue
        move = minimal_move(v, expected)
        if move:
            closable += 1
            print("    minimal single-threshold move: %s -> %.2f (delta %.2f)"
                  % (move[1], move[2], move[0]))
        else:
            print("    no single threshold within 0.20 closes this case")
    print("\nrows=%d closed_by_f_v5=%d closable_by_one_threshold=%d unclosable=%d"
          % (len(rows), hits, closable, len(rows) - hits - closable))
    return 0


def lattice():
    """Deterministic, label-free structural probe of f_v5's own constants.
    These vectors are generated here; they are NOT empirical observations."""
    vals = [0.0, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.55, 0.70, 0.85, 1.0]
    out = []
    for d in jv.DIMS:
        for val in vals:
            v = {k: 0.7 for k in jv.DIMS}
            v[d] = val
            out.append(v)
    for val in vals:
        out.append({k: val for k in jv.DIMS})
    return out


def sensitivity(delta=0.05):
    """How many lattice modes move when one frozen threshold is nudged ±delta.
    TH is restored on every path. Returns (corpus, rows)."""
    corpus, rows = lattice(), []
    base = [jv.f_v5(v) for v in corpus]
    originals = dict(jv.TH)
    try:
        for name in sorted(jv.TH):
            orig = originals[name]
            moved = []
            for sign in (1, -1):
                nv = round(orig + sign * delta, 4)
                if not (0.0 <= nv <= 1.0):
                    moved.append(None)
                    continue
                jv.TH[name] = nv
                moved.append(sum(jv.f_v5(v) != m for v, m in zip(corpus, base)))
                jv.TH[name] = orig
            rows.append({"threshold": name, "value": orig, "+delta": moved[0], "-delta": moved[1]})
    finally:
        jv.TH.update(originals)
    return corpus, rows


def cmd_sensitivity():
    corpus, rows = sensitivity()
    print("f_v5 threshold sensitivity (synthetic lattice, no labels)")
    print("  vectors=%d (generated here; not empirical), delta=0.05, fingerprint=%s"
          % (len(corpus), fingerprint()[:12]))
    print("  %-16s %6s %8s %8s" % ("threshold", "value", "+0.05", "-0.05"))
    for r in rows:
        print("  %-16s %6.2f %8s %8s"
              % (r["threshold"], r["value"],
                 "-" if r["+delta"] is None else r["+delta"],
                 "-" if r["-delta"] is None else r["-delta"]))
    inert = [r["threshold"] for r in rows if not r["+delta"] and not r["-delta"]]
    print("  inert at this probe (no mode changes): %s" % (", ".join(inert) if inert else "none"))
    print("  scope: structural sensitivity of the frozen constants over this lattice;")
    print("         not a calibration claim and no external data is used.")
    return 0


def selftest():
    t = []
    text = read(SPEC)
    entries = canon_entries(text)
    t.append(("parses every Appendix F entry", len(entries) == 9, len(entries)))
    t.append(("parses the four open cases",
              unresolved(entries) == ["CX-006", "CX-007", "CX-008", "CX-009"], unresolved(entries)))
    t.append(("canon consistency is clean", not consistency_problems(text, entries),
              consistency_problems(text, entries)))
    t.append(("generated register round-trips", json.loads(generated(entries))["entries"] == entries, []))
    bad_text = text.replace("[OPEN_COUNTEREXAMPLES:CX-006", "[OPEN_COUNTEREXAMPLES:CX-099", 1)
    t.append(("detects header / Appendix disagreement",
              any("header" in p for p in consistency_problems(bad_text, entries)), []))
    no_open = [dict(e, open="") if e["key"] == "CX-006" else e for e in entries]
    t.append(("detects a missing closure condition",
              any("CX-006 states no T:open" in p for p in consistency_problems(text, no_open)), []))
    v = {d: 0.7 for d in jv.DIMS}
    v["sov"] = 0.16
    before = jv.f_v5(v)
    move = minimal_move(v, "M8")
    t.append(("finds the smallest threshold move",
              before != "M8" and move is not None and move[1] == "sov_survival"
              and move[0] <= 0.05, (before, move)))
    t.append(("restores TH after the search", jv.TH["sov_survival"] == 0.15, jv.TH["sov_survival"]))
    t.append(("nearest gates are ordered",
              nearest_gates(v)[0][1] == "sov_survival", nearest_gates(v)))
    tr = jv.f_v5_trace(v)
    t.append(("decision trace agrees with f_v5",
              tr["mode"] == before and tr["step"] != "STEP-0", tr))
    t.append(("trace reports STEP-0 on a broken vector", jv.f_v5_trace({})["step"] == "STEP-0", []))
    _, srows = sensitivity()
    t.append(("sensitivity probe is deterministic", sensitivity()[1] == srows, []))
    t.append(("sensitivity restores TH", jv.TH["sov_survival"] == 0.15, jv.TH["sov_survival"]))
    failed = [(n, det) for n, ok, det in t if not ok]
    for n, ok, _ in t:
        print(("PASS " if ok else "FAIL ") + n)
    print("\n%d/%d passed" % (len(t) - len(failed), len(t)))
    return 1 if failed else 0


def main():
    p = argparse.ArgumentParser(description="Appendix F counterexample closure gate")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--selftest", action="store_true")
    for cmd in ("generate", "check", "report", "sensitivity"):
        g.add_argument("--" + cmd, action="store_true")
    g.add_argument("--eval", metavar="FILE.jsonl")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if a.generate:
        os.makedirs(os.path.dirname(REGISTER), exist_ok=True)
        text = generated(canon_entries(read(SPEC)))
        io.open(REGISTER, "w", encoding="utf-8", newline="\n").write(text)
        print("generated: %d counterexamples -> counterexamples/register.json"
              % len(canon_entries(read(SPEC))))
        return 0
    if a.check:
        return cmd_check()
    if a.report:
        return cmd_report()
    if a.sensitivity:
        return cmd_sensitivity()
    return cmd_eval(a.eval)


if __name__ == "__main__":
    sys.exit(main())
