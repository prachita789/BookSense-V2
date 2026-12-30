from time import perf_counter
import numpy as np
from app import app

cases = {
    "I am feeling sad": (
        "12394068 12902549 42025545 6571027 25107900 55115752 809428 42042209 13588082 1327836",
        "111111010?"),

    "I am demotivated": (
        "18986477 26233482 38895679 6452796 22609866 3215066 35924698 22371324 36860591 6088374",
        "1?11111?10"),

    "I want something funny": (
        "16268895 9739421 293027 450573 22816793 837646 9488341 24468960 20910157 511241",
        "1111111111"),

    "Fantasy involving dragons": (
        "35965782 86238 2319370 312043 231183 5296227 312050 138068 65666 415463",
        "1111111111"),

    "Mystery involving detectives": (
        "67270 668710 11819303 593059 39964873 15755751 764356 176327 631097 76951",
        "11111?1111")
}

client = app.test_client()

print("Books indexed:", len(app.extensions["books"].ids))

def fetch(q):

    start = perf_counter()

    r = client.get(
        "/api/finder",
        query_string={"q": q}
    )

    ms = (perf_counter() - start) * 1000

    if r.status_code != 200:
        raise RuntimeError((q, r.status_code))

    ids = [
        str(b["goodreads_id"])
        for b in r.get_json()["books"][:10]
    ]

    if len(set(ids)) != 10:
        raise ValueError(
            (q, "Expected 10 distinct books", ids)
        )

    return ids, ms


times = {q: [] for q in cases}

first = {
    q: fetch(q)[0]
    for q in cases
}

for _ in range(50):

    for q in cases:

        ids, ms = fetch(q)

        if ids != first[q]:
            raise ValueError(
                (q, "Ranking changed during test")
            )

        times[q].append(ms)


all_marks = []

for q, (books, labels) in cases.items():

    known = dict(zip(books.split(), labels))

    ids = first[q]

    marks = "".join(
        known.get(i, "?")
        for i in ids
    )

    all_marks.append(marks)

    p50, p95 = np.percentile(
        times[q], [50, 95]
    )

    print(
        f"\n{q} | median {p50:.1f} ms | p95 {p95:.1f} ms"
    )

    if ids != books.split():
        print("Changed ranking:", ids)

    print("Labels:", marks)


for k in (5, 10):

    s = "".join(
        m[:k] for m in all_marks
    )

    lo = s.count("1")
    hi = lo + s.count("?")

    print(
        f"Mean P@{k}: {lo/len(s):.0%} to {hi/len(s):.0%}"
    )
