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
        text_vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=50000,
            sublinear_tf=True,
            dtype=np.float32
        )

        self.text = text_vectorizer.fit_transform(descriptions)
        self.words = text_vectorizer.get_feature_names_out()

        # Keep multi-word genres together
        genre_vectorizer = TfidfVectorizer(
            token_pattern=r"[^|]+",
            dtype=np.float32
        )

        self.genres = genre_vectorizer.fit_transform(genres)
        self.genre_names = genre_vectorizer.get_feature_names_out()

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

    def explain(self, goodreads_id, match_id):

        i = self.lookup.get(goodreads_id)
        j = self.lookup.get(match_id)

        if i is None or j is None or i == j:
            return {}

        # Find features contributing to similarity
        def strongest(matrix, labels, limit):

            shared = matrix[i].multiply(matrix[j])

            order = np.argsort(
                -shared.data,
                kind="stable"
            )

            return [
                str(labels[shared.indices[k]])
                for k in order[:limit]
            ]

        return {
            "genres": strongest(
                self.genres,
                self.genre_names,
                3
            ),
            "words": strongest(
                self.text,
                self.words,
                2
            )
        }