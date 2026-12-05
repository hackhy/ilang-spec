#!/usr/bin/env python3
"""Checks for a published product, each one an acceptance item of its ACCEPTANCE.ilang.md.

    python products/check_product.py --dir products/<name> --iml [--codec DIR]
        <NAME>.iml is what the reference codec of IML compiles from <NAME>.ilang.md, and it decompiles back to
        <NAME>.ilang.md (MODULE::PRODUCT, PRODUCT-2). A document whose layout IML does not carry (blank lines)
        decompiles to the same lines without them; the check compares both files with blank lines removed and
        the compiled form byte for byte.
    python products/check_product.py --dir products/<name> --length MAX
        <NAME>.ilang.md holds at most MAX characters
    python products/check_product.py --dir products/<name> --site URL
        the file served at URL is byte-identical to <NAME>.ilang.md

The product directory holds exactly one *.ilang.md that is not ACCEPTANCE.ilang.md, and one *.iml beside it.
Exit code 0 when the check passes, 1 when it fails, 2 when it could not run. Standard library
only; git is needed just to identify a --codec checkout.
Without --codec the vendored runtime subset of the reference codec (vendor/iml-protocol,
pinned by its PIN file) is used, so the round trip needs no network.
"""
import argparse
import glob
import hashlib
import os
import subprocess
import sys
import urllib.request

# Vendored from ilang-ai/iml-protocol at CODEC_PIN; only iml/ and registry/, the
# runtime subset, are kept. PIN records the commit the copy came from.
VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "vendor", "iml-protocol")
CODEC_PIN = "98972e746cc900bd645ab367a7977a746f8482e1"  # iml-protocol, 0.6.0 (2026-11-08): the 0.6 registry, ::EXCLUDE as EX, the #iml/0.6/ header


def files(d):
    ilang = [p for p in glob.glob(os.path.join(d, "*.ilang.md")) if os.path.basename(p) != "ACCEPTANCE.ilang.md"]
    iml = glob.glob(os.path.join(d, "*.iml"))
    if len(ilang) != 1 or len(iml) != 1:
        print("expected one product document and one IML file in %s, found %s and %s" % (d, ilang, iml))
        sys.exit(2)
    return os.path.abspath(ilang[0]), os.path.abspath(iml[0])


def read(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def no_blank(b):
    return b"\n".join(l for l in b.split(b"\n") if l.strip()) + b"\n"


def codec_run(codec, args, path):
    r = subprocess.run([sys.executable, "-m", "iml"] + args + [path], cwd=codec, capture_output=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode("utf-8", "replace"))
        sys.exit(2)
    return r.stdout.replace(b"\r\n", b"\n")


def codec_pin(codec):
    """The commit a codec directory came from: a vendored copy carries a PIN
    file, a --codec checkout is read from git."""
    pin = os.path.join(codec, "PIN")
    if os.path.isfile(pin):
        with open(pin, encoding="utf-8") as f:
            return f.read().strip()
    r = subprocess.run(["git", "-C", codec, "rev-parse", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def check_iml(d, codec):
    ilang, iml = files(d)
    codec = codec or VENDOR
    head = codec_pin(codec)
    if head != CODEC_PIN:
        print("codec is at %s, the pin is %s" % (head[:12], CODEC_PIN[:12]))
        return 2
    ok1 = codec_run(codec, ["compile", "--document"], ilang) == read(iml)
    print("compile %s == %s: %s" % (os.path.basename(ilang), os.path.basename(iml), "yes" if ok1 else "NO"))
    ok2 = no_blank(codec_run(codec, ["decompile"], iml)) == no_blank(read(ilang))
    print("decompile %s == %s (blank lines aside): %s" % (os.path.basename(iml), os.path.basename(ilang), "yes" if ok2 else "NO"))
    return 0 if ok1 and ok2 else 1


def check_length(d, limit):
    ilang, _ = files(d)
    n = len(read(ilang).decode("utf-8"))
    print("%s: %d characters, limit %d" % (os.path.basename(ilang), n, limit))
    return 0 if n <= limit else 1


def check_site(d, url):
    ilang, _ = files(d)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ilang-spec products check)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            served = r.read().replace(b"\r\n", b"\n")
    except OSError as e:  # HTTPError (a 404), URLError (no DNS) and a timeout: the check could not run, exit 2
        print("could not fetch %s: %s" % (url, e))
        return 2
    a, b = hashlib.sha256(served).hexdigest(), hashlib.sha256(read(ilang)).hexdigest()
    print("served %s\nrepo   %s" % (a, b))
    return 0 if a == b else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", required=True, metavar="DIR", help="product directory")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--iml", action="store_true", help="check the IML compile / decompile round trip")
    g.add_argument("--length", type=int, metavar="MAX", help="maximum characters in the product document")
    g.add_argument("--site", metavar="URL", help="compare the document with the served copy")
    p.add_argument("--codec", metavar="DIR", help="use a local IML codec checkout instead of the vendored copy")
    a = p.parse_args()   # argparse exits 2 on a missing or malformed argument, the documented code
    if a.codec and not a.iml:
        p.error("--codec applies to --iml only")
    if a.iml:
        sys.exit(check_iml(a.dir, a.codec))
    if a.length is not None:
        sys.exit(check_length(a.dir, a.length))
    sys.exit(check_site(a.dir, a.site))
