"""Join the fragments of frontend/src/twin-page/ into the served frontend/twin-page.js.

    python -B tools/page_build.py              write frontend/twin-page.js from the fragments
    python -B tools/page_build.py --check      exit 1 when frontend/twin-page.js is not the join of the fragments
    python -B tools/page_build.py --self-test  the line-ending rule on bytes in memory (no file is read or written)

The fragments are joined in the order of their names (NN-name.js), with nothing added between them.
Line endings: one rule, canon(), for the build and the check: a line end is LF, with any CR right before it
dropped (CRLF, CRCRLF, ... become LF); any other CR is kept. Each fragment is put in that form, then joined;
the check compares the joined form with canon() of frontend/twin-page.js. The build writes the joined form
with the line end the existing frontend/twin-page.js uses (CRLF in a Windows checkout), or the first
fragment's when there is none, so a build is always followed by a passing check, and a fresh checkout plus
a build leaves both the working tree and the committed blob unchanged.
"""
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "frontend" / "src" / "twin-page"
TARGET = ROOT / "frontend" / "twin-page.js"
LINE_END = re.compile(rb"\r*\n")


def canon(data):
    return LINE_END.sub(b"\n", data)


def join(fragments):
    out = []
    for i, data in enumerate(fragments):
        data = canon(data)
        if not data.endswith(b"\n"):
            raise ValueError(i)
        out.append(data)
    return b"".join(out)


def render(joined, current, first):
    sample = current if current is not None else first
    crlf = sample.split(b"\n", 1)[0].endswith(b"\r")
    return joined.replace(b"\n", b"\r\n") if crlf else joined


def matches(joined, current):
    return current is not None and canon(current) == joined


def self_test():
    cases = [
        ([b"// a\n", b"// probe\r\r\n"], b"x\n"),
        ([b"// a\n", b"// probe\r\r\n"], b"x\r\n"),
        ([b"a\rb\n", b"c\r\n", b"\r\rd\n"], b"x\n"),
        ([b"a\rb\n", b"c\r\n", b"\r\rd\n"], b"x\r\n"),
        ([b"a\rb\n", b"c\r\n"], None),
        ([b"a\r\n", b"b\r\n"], None),
    ]
    rng = random.Random(185)
    for _ in range(3000):
        frags = [bytes(rng.choice(b"a\r\n") for _ in range(rng.randrange(8))) + b"\n" for _ in range(rng.randrange(1, 4))]
        cases.append((frags, rng.choice([None, b"x\n", b"x\r\n", b"x\r\r\n"])))
    bad = 0
    for frags, current in cases:
        joined = join(frags)
        out = render(joined, current, frags[0])
        if not matches(joined, out) or canon(out) != canon(b"".join(frags)):
            bad += 1
            print("  build then check fails: %r, target %r" % (frags, current))
    assert join([b"// a\n", b"// probe\r\r\n"]) == b"// a\n// probe\n"
    assert render(join([b"a\rb\n"]), b"x\n", b"") == b"a\rb\n"
    assert render(join([b"a\rb\n"]), b"x\r\n", b"") == b"a\rb\r\n"
    for joined, current in [(join([b"a\n"]), b"b\n"), (join([b"a\n"]), b"a\n\n"), (join([b"a\n"]), None),
                            (join([b"a\rb\n"]), b"ab\n"), (join([b"a\n", b"b\n"]), b"b\na\n")]:
        if matches(joined, current):
            bad += 1
            print("  check passes on a difference: %r, target %r" % (joined, current))
    for frags in ([b"a"], [b"a\n", b""], [b"a\n\r"]):
        try:
            join(frags)
            bad += 1
            print("  accepted a fragment without a final line end: %r" % (frags,))
        except ValueError:
            pass
    print("page build self-test: %s, %d cases" % ("PASS" if not bad else "FAIL", len(cases)))
    return 0 if not bad else 1


def main():
    args = sys.argv[1:]
    if "--self-test" in args:
        return self_test()
    parts = sorted(SOURCES.glob("[0-9][0-9]-*.js"))
    if not parts:
        sys.exit("page build: no fragments in %s" % SOURCES)
    fragments = [p.read_bytes() for p in parts]
    try:
        joined = join(fragments)
    except ValueError as e:
        sys.exit("page build: %s does not end with a line end" % parts[e.args[0]].relative_to(ROOT).as_posix())
    current = TARGET.read_bytes() if TARGET.exists() else None
    if "--check" in args:
        same = matches(joined, current)
        print("page build: %s, %d fragments; %s" % (
            "PASS" if same else "FAIL", len(parts),
            "frontend/twin-page.js is their join" if same else
            "frontend/twin-page.js differs from their join: edit frontend/src/twin-page/, then run tools/page_build.py"))
        return 0 if same else 1
    TARGET.write_bytes(render(joined, current, fragments[0]))
    print("page build: wrote frontend/twin-page.js from %d fragments" % len(parts))
    return 0


if __name__ == "__main__":
    sys.exit(main())