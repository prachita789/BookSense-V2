import json
import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


# Identify sample editions and book collections
COLLECTION = re.compile(
    r"\b(sampler|box(?:ed)?\s*set|omnibus)\b| / .+ / |#\d+\s*[-\u2013]\s*\d+",
    re.IGNORECASE
)


class GoodreadsRecommender:

    def __init__(self, books):

        # Map Goodreads IDs to matrix positions
        self.ids = [b["goodreads_id"] for b in books]

        self.lookup = {
            gid: i for i, gid in enumerate(self.ids)
        }

        # Normalize titles and author names for duplicate detection
        self.keys = [
            (
                re.sub(
                    r"\W+", " ", b["title"].casefold()
                ).strip(),

                (b["authors"] or "")
                .split(",")[0]
                .strip()
                .casefold()
            )
            for b in books
        ]

        # Exclude identifiable collections and sample editions
        self.skip = {
            i for i, b in enumerate(books)
            if COLLECTION.search(b["title"])
        }

        # Prepare book descriptions
        descriptions = [
            b["description"] or ""
            for b in books
        ]

        # Prepare genres
        genres = [
            "|".join(json.loads(b["genres"] or "[]") or [])
            for b in books
        ]

        # Convert descriptions into TF-IDF vectors
        self.text = TfidfVectorizer(
            stop_words="english",
            max_features=50000,
            sublinear_tf=True,
            dtype=np.float32
        ).fit_transform(descriptions)

        # Keep multi-word genres together
        self.genres = TfidfVectorizer(
            token_pattern=r"[^|]+",
            dtype=np.float32
        ).fit_transform(genres)

    def recommend(self, goodreads_id, limit=5):

        # Find the selected book
        i = self.lookup.get(goodreads_id)

        if i is None or limit <= 0:
            return []

        # Calculate cosine similarity
        text = self.text @ self.text[i].T
        genres = self.genres @ self.genres[i].T

        # Combine description and genre similarity
        scores = (
            0.7 * text + 0.3 * genres
        ).toarray().ravel()

        seen = {self.keys[i]}
        counts = Counter()
        results = []

        # Rank books by similarity
        for j in np.argsort(-scores, kind="stable"):

            if scores[j] <= 0:
                break

            key = self.keys[j]
            author = key[1]

            # Avoid duplicates and excessive author repetition
            if (
                j in self.skip
                or key in seen
                or (author and counts[author] >= 2)
            ):
                continue

            seen.add(key)
            counts[author] += 1

            results.append(self.ids[j])

            if len(results) == limit:
                break

        return results