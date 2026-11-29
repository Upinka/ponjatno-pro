"""Read-only dump of dzen-manual state for the lead agent."""
import json
import io
import collections
import sys
import os

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dzen-manual")


def load(name):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        return None
    with io.open(p, encoding="utf-8") as f:
        return json.load(f)


q = load("queue.json") or []
rw = load("rework.json") or []
pub = load("published.json") or {}
cat = load("catalog.json")

print("queue:", len(q), dict(collections.Counter(x.get("status", "(none)") for x in q)))
print("rework:", len(rw))
print("published:", len(pub))
print("catalog type:", type(cat).__name__, "len", len(cat) if hasattr(cat, "__len__") else "?")
print()
print("=== QUEUE ===")
for i, x in enumerate(q):
    print("%2d p=%s st=%s %-12s %s cover=%-42s cov_id=%s chars=%s" % (
        i, x.get("priority"), x.get("status", "-"), x.get("rubric", ""), x.get("pubid"),
        x.get("cover"), (x.get("cover_id") or "-")[:10], x.get("chars")))
    print("     ", x.get("title", "")[:95])
