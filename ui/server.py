"""Run from the project root with python ui/server.py."""
import argparse
import hashlib
import re
import json
import multiprocessing
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Import the benchmark runner from the project root.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from benchmark_existing import ALGORITHMS, EXACT, TIMEOUT, MEMORY_LIMIT, DP_LIMIT, run_one

LOCK = threading.Lock()
ASSETS = {"index.html": "text/html", "script.js": "text/javascript", "style.css": "text/css"}


MAX_ITEMS = 100_000
MAX_BYTES = 8 * 1024**2


# Accept integers from JSON and numeric strings from the form.
def number(value, name):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?\d{1,12}", value.strip()):
        return int(value)
    raise ValueError(f"{name} must be a whole number.")


def dimension(value, name):
    size = number(value, name)
    if not 1 <= size <= MAX_ITEMS:
        raise ValueError(f"{name} must be between 1 and {MAX_ITEMS:,}.")
    return size


def manual(size, text):
    n = dimension(size, "Universe size")
    # Keep explicit empty sets, since dropping one would renumber the rest.
    text = re.sub(r"\[\s*\]", "[EMPTY]", text)
    text = re.sub(r"\{\s*\}|\(\s*\)|∅", "[EMPTY]", text)
    text = re.sub(r"[}\])]\s*,?\s*(?=[{\[(])", ";", text)
    subsets = []
    # Strip optional labels and brackets before reading each subset.
    for row in re.split(r"[;\n|]+", text):
        row = re.sub(r"^\s*(?:S(?:et|ubset)?\s*_?\d+|[A-Za-z]|\d+)\s*[:=]", "", row, flags=re.I)
        row = re.sub(r"[\[\]{}(),]", " ", row).strip()
        if not row:
            continue
        if row.upper() == "EMPTY":
            subsets.append(set())
            continue
        if not re.fullmatch(r"\d+(?:\s+\d+)*", row):
            raise ValueError(f"Check subset {len(subsets)+1}. Use whole numbers separated by spaces or commas.")
        subsets.append({number(x, "Each element") for x in row.split()})
    if not subsets:
        raise ValueError("Add at least one subset. For example, type 1, 2, 3 on one line.")
    # Start at 1 unless a subset contains 0.
    seen = set().union(*subsets)
    first = 0 if 0 in seen else 1
    return set(range(first, n+first)), subsets, "Manual"


def artificial(data):
    # Check the generated JSON structure and any supplied costs.
    if not isinstance(data, dict) or not isinstance(data.get("subsets"), list):
        raise ValueError('JSON needs a "subsets" list and a universe or size.')
    if any(k in data and (not isinstance(data[k], list) or len(data[k]) != len(data["subsets"])
              or any(x != 1 for x in data[k])) for k in ("costs", "weights")):
        raise ValueError("Only unit-cost subsets are supported.")
    subsets = []
    for i, row in enumerate(data["subsets"]):
        if not isinstance(row, list):
            raise ValueError(f"Subset {i+1} must be a list of integers.")
        subsets.append({number(x, "Each element") for x in row})
    meta = data.get("metadata") or {}
    if not isinstance(meta, dict):
        raise ValueError("The metadata field must be an object.")
    # Use the listed universe or build it from its size.
    u = data.get("universe", data.get("n", meta.get("n")))
    if isinstance(u, list):
        universe = {number(x, "Universe element") for x in u}
    else:
        n = dimension(u, "Universe size")
        first = 0 if any(0 in s for s in subsets) else 1
        universe = set(range(first, n+first))
    for k, count in (("n", len(universe)), ("m", len(subsets))):
        if k in meta and number(meta[k], k) != count:
            raise ValueError(f"Metadata {k} does not match the data. Expected {count}.")
    return universe, subsets, "Artificial JSON"


def or_library(text):
    # Rows list the one-based subset IDs containing each element.
    tokens = iter(text.split())
    def read():
        value = next(tokens, None)
        if value is None:
            raise ValueError("This OR-Library file ends early. Check the dimensions and row counts.")
        return number(value, "Each OR-Library entry")
    n, m = dimension(read(), "Row count"), dimension(read(), "Column count")
    if any(read() != 1 for _ in range(m)):
        raise ValueError("This file has non-unit costs. Choose an unweighted OR-Library instance.")
    # Convert each element's membership list into subsets.
    subsets = [set() for _ in range(m)]
    for element in range(n):
        count = read()
        if not 0 <= count <= m:
            raise ValueError(f"Invalid membership count at row {element+1}.")
        for _ in range(count):
            column = read()
            if not 1 <= column <= m:
                raise ValueError(f"Row {element+1} needs subset IDs between 1 and {m}.")
            subsets[column-1].add(element)
    if next(tokens, None) is not None:
        raise ValueError("Extra numbers after the final row. Check the OR-Library header.")
    return set(range(n)), subsets, "OR-Library TXT"


def parse(data):
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Enter subsets or choose a nonempty file.")
    text = text.lstrip("\ufeff").strip()
    # Detect uploaded files by their contents.
    if data.get("mode") == "manual":
        u, sets, kind = manual(data.get("n"), text)
    elif data.get("mode") == "file":
        if text.startswith(("{", "[")):
            u, sets, kind = artificial(json.loads(text))
        else:
            u, sets, kind = or_library(text)
    else:
        raise ValueError("Select manual input or file upload.")
    # Check that the subsets cover exactly the given universe.
    dimension(len(u), "Universe size")
    dimension(len(sets), "Subset count")
    seen = set().union(*sets)
    if seen - u:
        raise ValueError(f"Element {min(seen-u)} is outside the universe. Check the size and numbering ({min(u)}–{max(u)}).")
    if u - seen:
        missing = sorted(u - seen)
        raise ValueError("No subset covers " + ", ".join(map(str,missing[:10])) +
                         (" and more" if len(missing)>10 else "") + ". Add the missing elements to a subset.")
    # Keep subset order in the ID so each run refers to the same indices.
    rows = [sorted(s) for s in sets]
    elements = sorted(u)
    key = hashlib.sha256(json.dumps([elements, rows]).encode()).hexdigest()
    # Limit the matrix preview while keeping the full instance for the solver.
    info = dict(key=key, kind=kind, n=len(u), m=len(sets), density=sum(map(len,sets))/(len(u)*len(sets)),
                elements=elements[:16], rows=[r[:40] for r in rows[:8]], sizes=list(map(len,rows[:8])))
    return {"universe":u,"subsets":sets}, info


def solve(data, instance, info):
    name = data.get("algorithm")
    if not isinstance(name,str) or name not in ALGORITHMS:
        raise ValueError("Choose one of the listed algorithms.")
    seed = number(data.get("seed",42), "Seed")
    if not 0 <= seed <= 2**32-1:
        raise ValueError("Seed must be between 0 and 4294967295.")
    # Run one solver at a time to avoid competing for resources.
    if not LOCK.acquire(blocking=False):
        raise ValueError("A solver is already running. Wait for it to finish.")
    try:
        # Use the same isolated worker, validation and resource limits as the benchmark.
        status, seconds, indices, peak, error = run_one(name, instance, seed)
    finally:
        LOCK.release()
    # Translate benchmark status codes into messages for the user.
    messages = {
        "timeout":f"Time limit reached ({TIMEOUT} s). Try Greedy for a faster cover.",
        "skipped_memory_risk":f"Bottom-up DP is limited to {DP_LIMIT} elements. Choose another algorithm.",
        "invalid_cover":"The returned subsets failed the coverage check.",
        "memory_limit":f"The worker exceeded {MEMORY_LIMIT} MiB. Try a different method.",
        "memory_error":"The worker ran out of memory.",
        "worker_crash":"The solver stopped unexpectedly. Try a smaller instance.",
        "startup_timeout":"The worker could not start in time."
    }
    if status != "ok":
        raise ValueError(messages.get(status, f"Solver error: {error}. Try another algorithm."))
    # Include the elements of each selected subset alongside its index.
    return dict(**info, algorithm=name, seed=seed, exact=name in EXACT, seconds=seconds,
                peak=peak, indices=indices, size=len(indices),
                cover=[sorted(instance['subsets'][i]) for i in indices])


class Handler(BaseHTTPRequestHandler):
    def send_data(self, code, payload, mime="application/json"):
        if isinstance(payload,dict):
            payload = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; object-src 'none'")
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def do_GET(self):
        # Serve the benchmark settings and the three interface files.
        path = self.path.split('?')[0].lstrip('/') or 'index.html'
        if path == "api/config":
            return self.send_data(200,dict(methods=list(ALGORITHMS),exact=sorted(EXACT),timeout=TIMEOUT,
                                          memory=MEMORY_LIMIT,limit=DP_LIMIT,maxBytes=MAX_BYTES))
        if path not in ASSETS:
            return self.send_error(404)
        self.send_data(200,(HERE/path).read_bytes(),ASSETS[path])

    def do_POST(self):
        # Check the request origin, endpoint and content type before reading the body.
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}",f"localhost:{port}") or self.headers.get("Origin","http://"+host)!="http://"+host:
            return self.send_error(403)
        if self.path not in ("/api/preview","/api/solve") or self.headers.get_content_type()!="application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length",0))
            if not 0<size<=MAX_BYTES*2+4096:
                raise ValueError("Please use a file under 8 MiB.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError("Invalid request.")
            # Preview and solve share the same input checks.
            instance, info = parse(data)
            self.send_data(200,info if self.path.endswith("preview") else solve(data,instance,info))
        except (json.JSONDecodeError,UnicodeError,RecursionError):
            self.send_data(400,{"error":"Could not read the file. Check the JSON brackets and commas or use OR-Library text."})
        except ValueError as exc:
            self.send_data(400,{"error":str(exc)})
        except Exception as exc:
            print("Run failed:",exc)
            self.send_data(500,{"error":"Run failed. Check the terminal for details."})


if __name__=="__main__":
    multiprocessing.freeze_support()
    os.environ["PYTHONHASHSEED"]="0"
    args = argparse.ArgumentParser()
    args.add_argument("--port",type=int,default=8765)
    args.add_argument("--no-browser",action="store_true")
    options=args.parse_args()
    # Start the local server and optionally open the browser.
    with ThreadingHTTPServer(("127.0.0.1",options.port),Handler) as server:
        url=f"http://127.0.0.1:{server.server_port}"
        print(f"Coverlab is running at {url}. Press Ctrl+C to stop.",flush=True)
        if not options.no_browser:
            threading.Timer(.4,webbrowser.open,args=[url]).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
