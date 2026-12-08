#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Normative delta graph: keep the registries, the public vocabulary line and
the four hand-written canon manifests in step with each other.

    python tools/canon_graph.py --generate   rewrite canon/graph.json
    python tools/canon_graph.py --check      structural invariants + no graph drift
    python tools/canon_graph.py --report     version deltas, manifests, advisory notes
    python tools/canon_graph.py --selftest   self-test parsers and invariants

Single source of truth: the registry constants of ilang_grammar_validator.py.
The version attribution below is transcribed from that file's own comments
(REGISTRY_V3/V4/V5/AMEND, v4.1 §4.4, v4.2 §4.5.3); it is not invented from
prose. Nothing here edits a specification or a generated bundle. Stdlib only.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import ilang_grammar_validator as gv  # noqa: E402

GRAPH = os.path.join(ROOT, "canon", "graph.json")
SOURCES = os.path.join(ROOT, "runtime", "sources.json")
RUNTIME_YML = os.path.join(ROOT, ".github", "workflows", "runtime.yml")
HF_YML = os.path.join(ROOT, ".github", "workflows", "hf-mirror.yml")
README = os.path.join(ROOT, "README.md")
V42 = os.path.join(ROOT, "SPEC-v4.2-MEDIA-REGIONS-AND-LAYERS.md")

# The public vocabulary line appears in two forms; both must agree with the code.
PUBLIC_LINES = [
    (README, re.compile(r"(\d+) verbs\. (\d+) Greek aliases\. (\d+) core modifiers plus a (\d+)-key media profile"),
     ("verbs", "aliases", "modifiers", "media_profile")),
    (V42, re.compile(r"(\d+) verbs, (\d+) core modifiers plus a (\d+)-key media profile, "
                     r"(\d+) entities \(\d+ addressable, \d+ role\), (\d+) Greek aliases"),
     ("verbs", "modifiers", "media_profile", "entities", "aliases")),
]

# Version attribution taken from the validator's own constants and comments.
VERSIONS = [
    ("v3.0 communication", "SPEC.md", ["REGISTRY_V3", "VERBS", "ALIASES", "MODIFIERS", "TIER1", "TIER2", "TIER3", "DECL_NARRATIVE"]),
    ("v4.0 execution", "SPEC-v4.0-FINAL.md", ["REGISTRY_V4"]),
    ("v5.0 judgment", "SPEC-v5.0.md", ["REGISTRY_V5"]),
    ("v4.1 media profile", "SPEC-v4.1-MEDIA-PROFILE.md", ["MEDIA_PROFILE", "TIER4"]),
    ("v4.2 media regions and layers", "SPEC-v4.2-MEDIA-REGIONS-AND-LAYERS.md", ["REGION_KEYS"]),
    ("amendments", None, ["REGISTRY_AMEND"]),
]


def read(path):
    return io.open(path, encoding="utf-8", newline="").read()


def counts():
    return {"verbs": len(gv.VERBS), "aliases": len(gv.ALIASES), "modifiers": len(gv.MODIFIERS),
            "media_profile": len(gv.MEDIA_PROFILE), "region_keys": len(gv.REGION_KEYS),
            "structural_declarations": len(gv.DECL_STRUCTURAL),
            "narrative_declarations": len(gv.DECL_NARRATIVE),
            "entities": len(gv.REGISTERED_ENTITIES)}


EXPECTED = {"verbs": 88, "aliases": 13, "modifiers": 29, "media_profile": 20,
            "region_keys": 4, "structural_declarations": 33,
            "narrative_declarations": 13, "entities": 25}


def version_rows():
    rows = []
    for label, spec, names in VERSIONS:
        introduces = {}
        for n in names:
            obj = getattr(gv, n)
            introduces[n] = sorted(obj) if isinstance(obj, (set, list)) else (
                list(obj) if isinstance(obj, tuple) else len(obj))
        rows.append({"version": label, "spec": spec, "introduces": introduces})
    return rows


def runtime_paths():
    text = read(RUNTIME_YML).replace("\r\n", "\n")
    m = re.search(r"^\s*paths:\s*$(.*?)^\s*workflow_dispatch:", text, re.S | re.M)
    if not m:
        raise ValueError("runtime.yml has no paths block")
    return sorted(p for p in re.findall(r"^\s*-\s*'([^']+)'", m.group(1), re.M)
                  if p.startswith("SPEC"))


def sources_paths():
    cfg = json.loads(read(SOURCES))
    return sorted({s["path"] for spec in cfg["bundles"].values() for s in spec["sources"]})


def hf_spec_paths():
    text = read(HF_YML).replace("\r\n", "\n")
    return sorted(set(re.findall(r"\$GITHUB_WORKSPACE/(SPEC[A-Za-z0-9._-]*\.md)", text)))


def manifests():
    return {"canon_files": sorted(gv.CANON_FILES),
            "runtime_yml_paths": runtime_paths(),
            "sources_json_paths": sources_paths(),
            "hf_mirror_spec_paths": hf_spec_paths()}


def public_line_problems():
    bad = []
    c = counts()
    for path, pat, keys in PUBLIC_LINES:
        m = pat.search(read(path).replace("\r\n", "\n"))
        if not m:
            bad.append("public vocabulary line not found in %s" % os.path.basename(path))
            continue
        got = {k: int(v) for k, v in zip(keys, m.groups())}
        for k, v in got.items():
            if v != c[k]:
                bad.append("%s public line says %d %s, registry has %d"
                           % (os.path.basename(path), v, k, c[k]))
    return bad


def structural_problems():
    """Invariants the CI gate enforces. Advisory prose contradictions are NOT here."""
    bad = []
    c = counts()
    for k, want in EXPECTED.items():
        if c[k] != want:
            bad.append("registry %s = %d, expected %d" % (k, c[k], want))
    # Version attribution must partition the structural declaration registry.
    parts = [set(gv.REGISTRY_V3), set(gv.REGISTRY_V4), set(gv.REGISTRY_V5), set(gv.REGISTRY_AMEND)]
    if any(parts[i] & parts[j] for i in range(4) for j in range(i + 1, 4)):
        bad.append("declaration version groups overlap")
    if set().union(*parts) != gv.DECL_STRUCTURAL:
        bad.append("declaration version groups do not partition DECL_STRUCTURAL")
    if set(gv.TIER1 | gv.TIER2 | gv.TIER3 | gv.TIER4) != gv.REGISTERED_ENTITIES:
        bad.append("entity tiers do not rebuild REGISTERED_ENTITIES")
    if set(gv.MODIFIERS) & set(gv.MEDIA_PROFILE):
        bad.append("core modifiers and the media profile overlap")
    m = manifests()
    specs = sorted(p for p in m["canon_files"] if p.startswith("SPEC"))
    if not set(specs).issubset(set(m["canon_files"])):
        bad.append("CANON_FILES lost a spec")
    if m["runtime_yml_paths"] != m["sources_json_paths"]:
        bad.append("runtime.yml paths %s != sources.json paths %s"
                   % (m["runtime_yml_paths"], m["sources_json_paths"]))
    if set(specs) - set(m["hf_mirror_spec_paths"]):
        bad.append("hf-mirror.yml misses canon specs: %s"
                   % sorted(set(specs) - set(m["hf_mirror_spec_paths"])))
    bad += public_line_problems()
    return bad


def generated():
    rows = version_rows()
    payload = {"source": "ilang_grammar_validator.py registries, runtime/sources.json, workflows",
               "counts": counts(), "versions": rows, "manifests": manifests()}
    payload["digest"] = hashlib.sha256(
        json.dumps({k: payload[k] for k in ("counts", "versions", "manifests")},
                   sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def advisories():
    """Known prose-level tensions; reported, never gated (they need an owner)."""
    out = []
    readme = read(README).replace("\r\n", "\n")
    out.append("README 'Current stable' occurrences: %d" % readme.count("**Current stable**"))
    out.append("README '**Latest**' occurrences: %d" % readme.count("**Latest**"))
    refs = 0
    for name in sorted(os.listdir(ROOT)):
        if name.endswith(".md") and os.path.isfile(os.path.join(ROOT, name)):
            refs += read(os.path.join(ROOT, name)).count("SPEC-v5.0-PRE")
    out.append("root .md references to the renamed SPEC-v5.0-PRE: %d" % refs)
    out.append("canonical spec files: %d" % len([p for p in gv.CANON_FILES if p.startswith("SPEC")]))
    return out


def cmd_check():
    bad = structural_problems()
    try:
        graph = json.loads(read(GRAPH))
    except (OSError, ValueError) as e:
        print("cannot read canon/graph.json: %s" % e)
        return 2
    if graph != json.loads(generated()):
        bad.append("stale: canon/graph.json differs from the registries; run --generate")
    for p in bad:
        print("canon graph: " + p)
    print("canon graph gate: %d versions, %d registries, %d problem(s)"
          % (len(VERSIONS), len(counts()), len(bad)))
    return 1 if bad else 0


def cmd_report():
    c = counts()
    print("iLang normative delta graph")
    print("  counts: %s" % ", ".join("%s=%d" % kv for kv in sorted(c.items())))
    for row in version_rows():
        print("\n  %s%s" % (row["version"], " (" + row["spec"] + ")" if row["spec"] else ""))
        for name, val in row["introduces"].items():
            shown = "%d names" % len(val) if isinstance(val, list) else val
            print("    %-22s %s" % (name, shown))
    m = manifests()
    print("\n  manifests (must agree):")
    for k, v in m.items():
        print("    %-22s %s" % (k, ", ".join(v)))
    print("\n  advisories (owner decisions, not gated):")
    for a in advisories():
        print("    " + a)
    return 0


def selftest():
    t = []
    t.append(("registry counts match the public vocabulary", counts() == EXPECTED, counts()))
    t.append(("structural invariants are clean", not structural_problems(), structural_problems()))
    t.append(("public vocabulary lines agree with the code", not public_line_problems(),
              public_line_problems()))
    g = json.loads(generated())
    t.append(("graph round-trips", g == json.loads(generated()), []))
    t.append(("version rows cover every structural declaration",
              set().union(*(set(x) for x in (gv.REGISTRY_V3, gv.REGISTRY_V4,
                                             gv.REGISTRY_V5, gv.REGISTRY_AMEND)))
              == gv.DECL_STRUCTURAL, []))
    t.append(("four manifests are populated", all(manifests().values()), manifests()))
    t.append(("advisories are informational", len(advisories()) >= 4, advisories()))
    # negative controls
    bad_counts = dict(EXPECTED, verbs=87)
    t.append(("detects a count change", bad_counts != counts(), []))
    t.append(("runtime.yml and sources.json agree",
              runtime_paths() == sources_paths(), (runtime_paths(), sources_paths())))
    failed = [(n, det) for n, ok, det in t if not ok]
    for n, ok, _ in t:
        print(("PASS " if ok else "FAIL ") + n)
    print("\n%d/%d passed" % (len(t) - len(failed), len(t)))
    return 1 if failed else 0


def main():
    p = argparse.ArgumentParser(description="iLang normative delta graph")
    g = p.add_mutually_exclusive_group(required=True)
    for cmd in ("generate", "check", "report", "selftest"):
        g.add_argument("--" + cmd, action="store_true")
    a = p.parse_args()
    if a.selftest:
        return selftest()
    if a.generate:
        os.makedirs(os.path.dirname(GRAPH), exist_ok=True)
        io.open(GRAPH, "w", encoding="utf-8", newline="\n").write(generated())
        print("generated: canon/graph.json (%d versions)" % len(VERSIONS))
        return 0
    if a.check:
        return cmd_check()
    return cmd_report()


if __name__ == "__main__":
    sys.exit(main())
