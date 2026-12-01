"""Small, real demos used by the offline planner.

Each demo is a complete program that runs on a stock python3 with no third-party
packages, finishes in well under a second, and prints output the renderer can
show truthfully. They exist so a run without any LLM key still produces genuine
code and terminal scenes instead of generic slides.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Demo:
    key: str
    keywords: tuple[str, ...]
    heading: str
    filename: str
    code: str
    command: str
    highlight: tuple[int, ...]
    code_narration: str
    run_narration: str
    flow: tuple[tuple[str, str, str], ...]
    flow_narration: str
    bullets: tuple[str, ...] = field(default_factory=tuple)


DEMOS: tuple[Demo, ...] = (
    Demo(
        key="decorators",
        keywords=("decorator", "decorators", "wrapper", "higher order", "closure"),
        heading="A decorator in twelve lines",
        filename="timed.py",
        code=(
            "import time\n"
            "\n"
            "def timed(fn):\n"
            "    def wrapper(*args, **kwargs):\n"
            "        start = time.perf_counter()\n"
            "        result = fn(*args, **kwargs)\n"
            "        ms = (time.perf_counter() - start) * 1000\n"
            "        print(f\"{fn.__name__} took {ms:.2f} ms\")\n"
            "        return result\n"
            "    return wrapper\n"
            "\n"
            "@timed\n"
            "def work(n):\n"
            "    return sum(i * i for i in range(n))\n"
            "\n"
            "print(\"result\", work(1000))"
        ),
        command="python3 timed.py",
        highlight=(3, 4, 13),
        code_narration=(
            "A decorator is a function that takes another function and returns a replacement. "
            "Here timed wraps work in a closure that measures the call."
        ),
        run_narration=(
            "Run it and the wrapper prints the real elapsed time, then returns the original result. "
            "Nothing about work itself changed."
        ),
        flow=(("fn", "work()", "service"), ("wrap", "wrapper", "service"),
              ("out", "result", "file")),
        flow_narration=(
            "The call enters the wrapper, the wrapper calls the original function, "
            "and the result travels back out through the wrapper."
        ),
        bullets=("Functions are objects", "A closure keeps the original", "Decorators compose"),
    ),
    Demo(
        key="generators",
        keywords=("generator", "generators", "yield", "iterator", "lazy", "stream"),
        heading="Batching with a generator",
        filename="batches.py",
        code=(
            "def batches(items, size):\n"
            "    for start in range(0, len(items), size):\n"
            "        yield items[start:start + size]\n"
            "\n"
            "rows = list(range(1, 11))\n"
            "\n"
            "for batch in batches(rows, 4):\n"
            "    print(\"batch\", batch)"
        ),
        command="python3 batches.py",
        highlight=(1, 2, 3),
        code_narration=(
            "A generator yields one batch at a time. The loop pauses at yield and resumes "
            "on the next iteration."
        ),
        run_narration=(
            "The real output shows three batches. Memory stays flat because only one slice "
            "exists at a time."
        ),
        flow=(("rows", "rows", "db"), ("gen", "generator", "service"), ("sink", "consumer", "service")),
        flow_narration=(
            "Rows flow through the generator one slice at a time, and the consumer never holds "
            "the whole table."
        ),
        bullets=("yield pauses a function", "Constant memory", "Composes with loops"),
    ),
    Demo(
        key="dataclasses",
        keywords=("dataclass", "dataclasses", "type hint", "type hints", "typing", "model", "schema"),
        heading="Data with behaviour",
        filename="order.py",
        code=(
            "from dataclasses import dataclass\n"
            "\n"
            "@dataclass(frozen=True)\n"
            "class Order:\n"
            "    sku: str\n"
            "    qty: int = 1\n"
            "    tags: tuple[str, ...] = ()\n"
            "\n"
            "order = Order(\"KB-01\", 2, (\"sale\",))\n"
            "print(order)\n"
            "print(order == Order(\"KB-01\", 2, (\"sale\",)))"
        ),
        command="python3 order.py",
        highlight=(3, 4, 8),
        code_narration=(
            "A dataclass writes the boilerplate for you: init, repr and equality. Frozen makes "
            "the instance immutable, so it is safe to share."
        ),
        run_narration=(
            "The real output prints the readable repr, then True, because two orders with the "
            "same values compare equal."
        ),
        flow=(("raw", "request json", "client"), ("model", "Order", "service"), ("db", "storage", "db")),
        flow_narration=(
            "Raw JSON becomes a typed object, and that object is what the rest of the code passes "
            "around."
        ),
        bullets=("Less boilerplate", "Equality for free", "Immutable when frozen"),
    ),
    Demo(
        key="asyncio",
        keywords=("async", "asyncio", "await", "concurrency", "concurrent", "event loop"),
        heading="Three calls, one thread",
        filename="gather.py",
        code=(
            "import asyncio\n"
            "\n"
            "async def fetch(name, delay):\n"
            "    await asyncio.sleep(delay)\n"
            "    print(f\"{name} done after {delay}s\")\n"
            "    return name\n"
            "\n"
            "async def main():\n"
            "    await asyncio.gather(\n"
            "        fetch(\"db\", 0.05),\n"
            "        fetch(\"cache\", 0.02),\n"
            "        fetch(\"api\", 0.08),\n"
            "    )\n"
            "\n"
            "asyncio.run(main())"
        ),
        command="python3 gather.py",
        highlight=(3, 4, 9),
        code_narration=(
            "Each coroutine sleeps without holding the thread. gather starts all three, then "
            "waits for the slowest."
        ),
        run_narration=(
            "The real output finishes in the order the delays allow: cache, then db, then api. "
            "Total wait is the slowest call, not the sum."
        ),
        flow=(("loop", "event loop", "service"), ("db", "db call", "db"), ("api", "api call", "client")),
        flow_narration=(
            "One event loop drives every call. While one waits on the network the others keep "
            "moving."
        ),
        bullets=("await yields control", "gather runs concurrently", "One thread, many waits"),
    ),
    Demo(
        key="queue",
        keywords=("queue", "queues", "backpressure", "worker", "workers", "producer", "consumer",
                  "message", "broker", "kafka", "rabbit"),
        heading="A bounded queue",
        filename="pipeline.py",
        code=(
            "import queue, threading, time\n"
            "\n"
            "jobs = queue.Queue(maxsize=4)\n"
            "\n"
            "def producer():\n"
            "    for i in range(5):\n"
            "        jobs.put(i)\n"
            "        print(\"produced\", i, \"depth\", jobs.qsize())\n"
            "        time.sleep(0.01)\n"
            "\n"
            "def consumer():\n"
            "    while True:\n"
            "        item = jobs.get()\n"
            "        if item is None:\n"
            "            break\n"
            "        print(\"consumed\", item)\n"
            "\n"
            "t = threading.Thread(target=consumer)\n"
            "t.start()\n"
            "producer()\n"
            "jobs.put(None)\n"
            "t.join()"
        ),
        command="python3 pipeline.py",
        highlight=(3, 6, 13),
        code_narration=(
            "The queue has a maximum size. put blocks when it is full, so a fast producer cannot "
            "run away from a slow consumer."
        ),
        run_narration=(
            "The real output interleaves production and consumption, and depth stays at or below "
            "the limit."
        ),
        flow=(("p", "producer", "service"), ("q", "queue", "queue"), ("c", "consumer", "service")),
        flow_narration=(
            "Producers write to the queue, consumers read from it, and the queue absorbs the "
            "difference in speed."
        ),
        bullets=("Bounded is safer", "Depth is the health signal", "Retries stay cheap"),
    ),
    Demo(
        key="http",
        keywords=("http", "api", "endpoint", "server", "rest", "web", "route", "request", "response"),
        heading="A real HTTP round trip",
        filename="server.py",
        code=(
            "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
            "import json, threading, urllib.request\n"
            "\n"
            "class Handler(BaseHTTPRequestHandler):\n"
            "    def do_GET(self):\n"
            "        body = json.dumps({\"route\": self.path, \"ok\": True}).encode()\n"
            "        self.send_response(200)\n"
            "        self.send_header(\"Content-Type\", \"application/json\")\n"
            "        self.send_header(\"Content-Length\", str(len(body)))\n"
            "        self.end_headers()\n"
            "        self.wfile.write(body)\n"
            "    def log_message(self, *args):\n"
            "        pass\n"
            "\n"
            "server = HTTPServer((\"127.0.0.1\", 0), Handler)\n"
            "port = server.server_address[1]\n"
            "threading.Thread(target=server.serve_forever, daemon=True).start()\n"
            "\n"
            "url = f\"http://127.0.0.1:{port}/health\"\n"
            "with urllib.request.urlopen(url) as response:\n"
            "    print(\"status\", response.status)\n"
            "    print(response.read().decode())\n"
            "server.shutdown()"
        ),
        command="python3 server.py",
        highlight=(5, 6, 7),
        code_narration=(
            "This is a real server on a real socket. The handler builds a JSON body and sends "
            "the status, content type and length."
        ),
        run_narration=(
            "The client calls it over loopback and prints the actual status and body. Nothing "
            "here is mocked."
        ),
        flow=(("c", "client", "client"), ("s", "server", "service"), ("j", "json body", "file")),
        flow_narration=(
            "The request goes to the server, the server builds a response, and the body travels "
            "back to the client."
        ),
        bullets=("Status, headers, body", "Loopback is still a network", "Print what you got"),
    ),
    Demo(
        key="sqlite",
        keywords=("database", "sql", "sqlite", "query", "index", "storage", "persistence"),
        heading="Grouping in SQL",
        filename="query.py",
        code=(
            "import sqlite3\n"
            "\n"
            "db = sqlite3.connect(\":memory:\")\n"
            "db.execute(\"CREATE TABLE orders (sku TEXT, qty INTEGER)\")\n"
            "db.executemany(\n"
            "    \"INSERT INTO orders VALUES (?, ?)\",\n"
            "    [(\"KB-01\", 2), (\"MS-02\", 1), (\"KB-01\", 3)],\n"
            ")\n"
            "db.commit()\n"
            "\n"
            "rows = db.execute(\n"
            "    \"SELECT sku, SUM(qty) FROM orders GROUP BY sku ORDER BY sku\"\n"
            ")\n"
            "for sku, total in rows:\n"
            "    print(sku, total)"
        ),
        command="python3 query.py",
        highlight=(11, 12, 13),
        code_narration=(
            "The table lives in memory for the demo. GROUP BY collapses rows per SKU and SUM "
            "adds the quantities."
        ),
        run_narration=(
            "The real output shows two rows, because the three inserts collapse into two SKUs."
        ),
        flow=(("t", "orders table", "db"), ("q", "GROUP BY", "service"), ("r", "result rows", "file")),
        flow_narration=(
            "Rows enter the table, the query groups them, and the result comes back as tuples."
        ),
        bullets=("Group in the database", "Bind parameters", "Read the plan"),
    ),
    Demo(
        key="cache",
        keywords=("cache", "caching", "memo", "memoize", "performance", "optimisation", "optimization"),
        heading="Caching with one line",
        filename="fib.py",
        code=(
            "from functools import lru_cache\n"
            "\n"
            "@lru_cache(maxsize=None)\n"
            "def fib(n):\n"
            "    return n if n < 2 else fib(n - 1) + fib(n - 2)\n"
            "\n"
            "print(\"fib(60) =\", fib(60))\n"
            "print(fib.cache_info())"
        ),
        command="python3 fib.py",
        highlight=(3, 4),
        code_narration=(
            "lru_cache remembers every result. Without it fib(60) would take centuries; with it, "
            "sixty calls."
        ),
        run_narration=(
            "The real output prints the value and the cache statistics, so you can see the hits."
        ),
        flow=(("call", "fib(60)", "client"), ("cache", "lru_cache", "queue"), ("fn", "fib()", "service")),
        flow_narration=(
            "A call checks the cache first, and only misses reach the function body."
        ),
        bullets=("Cache key is the arguments", "Hits cost almost nothing", "Measure the hit rate"),
    ),
)


STRONG_KEYWORDS = frozenset({
    "decorator", "decorators", "generator", "generators", "yield", "dataclass",
    "dataclasses", "asyncio", "async", "await", "coroutine", "queue", "queues",
    "backpressure", "kafka", "rabbit", "http", "api", "endpoint", "sqlite", "sql",
    "cache", "caching", "memoize", "memo",
})


def find_demos(topic: str, limit: int = 3, strict: bool = False) -> list[Demo]:
    """Return demos whose keywords appear in the topic, best match first.

    ``strict`` ignores generic words such as "model" or "request" so a beat can
    only claim a demo when it is clearly about that demo's subject.
    """
    text = f" {re.sub(r'[^a-z0-9]+', ' ', topic.lower())} "
    scored: list[tuple[int, Demo]] = []
    for demo in DEMOS:
        score = 0
        for keyword in demo.keywords:
            if strict and keyword not in STRONG_KEYWORDS:
                continue
            if f" {keyword} " in text:
                score += 3 if " " not in keyword else 2
        if score:
            scored.append((score, demo))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [demo for _, demo in scored[:limit]]
