"""juped: json lines.

Checks a log file that should hold one JSON object per line.

>>> check('{"ts": "2024-05-01T10:00:00Z", "msg": "up"}')[:2]
('ok', 'valid record')
>>> check('{"ts": "2024-05-01 10:00:00", "msg": "up"}')[0]
'warn'
>>> check('\\x1b[31m{"ts": 1714557600}\\x1b[0m')[0]
'fix'
>>> check('  at main (app.js:3)')[0]
'fix'
>>> check('not json')[0]
'warn'
>>> run([])
2
"""
import json
import re
import sys

VERSION = "0.3.6"

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
TS_KEYS = ("ts", "time", "timestamp", "@timestamp")
ISO_TZ = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?(Z|[+-]\d\d:?\d\d)$")
ID = re.compile(r"[0-9a-fA-F]{16}|[0-9a-fA-F]{32}|[0-9a-fA-F-]{36}|[A-Za-z0-9+/_-]{22,24}={0,2}")


def stamp_kind(v):
    """Classify a timestamp value as 'iso', 'epoch', 'naive' or 'other'."""
    if isinstance(v, (int, float)):
        return "epoch"
    if isinstance(v, str):
        if ISO_TZ.match(v):
            return "iso"
        if re.match(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d", v):
            return "naive"
    return "other"


def check(line):
    """Return (status, note, fixed_text, record_or_None) for one line."""
    clean = ANSI.sub("", line)
    colour = clean != line
    try:
        rec = json.loads(clean)
    except ValueError:
        if line[:1] in (" ", "\t") or clean.startswith(("Traceback", "at ", "Caused by")):
            return "fix", "multi-line stack traces break line-oriented tools", clean.strip(), None
        return "warn", "not valid JSON", clean, None
    if not isinstance(rec, dict):
        return "warn", "line is valid JSON but not an object", clean, rec
    if colour:
        return "fix", "ANSI colour codes end up in files when a TTY is detected wrongly", clean, rec
    key = next((k for k in TS_KEYS if k in rec), None)
    if key is None:
        return "warn", "record has no timestamp field", clean, rec
    if stamp_kind(rec[key]) == "naive":
        return "warn", "time zones are often implied rather than written", clean, rec
    tid = rec.get("trace_id", rec.get("traceId"))
    if tid is not None and not ID.fullmatch(str(tid)):
        return "warn", "trace IDs may be hex, UUIDs or base64; this one is none of them", clean, rec
    return "ok", "valid record", clean, rec


def run(argv):
    """Check the inputs named in argv and return an exit code."""
    quiet = fix = stdin = as_json = False
    files, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--quiet":
            quiet = True
        elif a == "--fix":
            fix = True
        elif a == "-":
            stdin = True
        elif a == "--report":
            if i + 1 < len(argv) and argv[i + 1] == "json":
                as_json = True
                i += 1
        elif a.startswith("--"):
            print("juped: unknown flag " + a, file=sys.stderr)
            return 2
        else:
            files.append(a)
        i += 1
    if not files and not stdin:
        print("usage: juped FILE", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if stdin else open(files[0], encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        print("juped: cannot read " + ("stdin" if stdin else files[0]), file=sys.stderr)
        return 2
    code, first_kind, out = 0, None, []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        status, note, fixed, rec = check(line)
        if status == "ok" and rec is not None:
            k = stamp_kind(rec[next(k for k in TS_KEYS if k in rec)])
            first_kind = first_kind or k
            if k != first_kind:
                status, note = "warn", "timestamps come in several formats in the same file once services are mixed"
        if note.startswith("multi-line") and out and isinstance(out[-1], dict):
            out[-1]["stack"] = (out[-1].get("stack", "") + "\n" + fixed).strip()
        else:
            out.append(rec if isinstance(rec, dict) else fixed)
        if status != "ok":
            code = 1
        if not quiet:
            print(json.dumps({"line": n, "status": status, "note": note}) if as_json
                  else "juped: line %d: %s - %s" % (n, status, note))
    if fix:
        data = "".join((json.dumps(r) if isinstance(r, dict) else str(r)) + "\n" for r in out)
        if stdin:
            sys.stdout.write(data)
        else:
            with open(files[0] + ".fixed", "w", encoding="utf-8") as f:
                f.write(data)
    return code


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
