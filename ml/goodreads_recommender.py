import json
import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from ml.description_cleaner import clean_description
from utils.author_utils import author_key

# Exclude generic words from recommendation explanations
GENERIC_WORDS = {
    "acclaimed", "author", "book", "books", "boy", "character",
    "characters", "course", "easy", "edition", "girl", "group",
    "literature", "novel", "publisher", "really", "story",
    "suddenly", "written"
}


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

                author_key(b["authors"])
            )
            for b in books
        ]

        # Exclude identifiable collections and sample editions
        self.skip = {
            i for i, b in enumerate(books)
            if COLLECTION.search(b["title"])
        }

        # Remove publisher notices before vectorization
        descriptions = [
            clean_description(b["description"])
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

        # Identify words occurring in more than 5% of books
        counts = np.bincount(
            self.text.indices,
            minlength=len(self.words)
        )

        self.common_words = counts > max(2, len(books) * 0.05)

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

        # Find meaningful shared features
        def strongest(matrix, labels, limit, *, words=False):

            shared = matrix[i].multiply(matrix[j])

            order = np.argsort(
                -shared.data,
                kind="stable"
            )

            result = []

            for k in order:

                column = shared.indices[k]
                label = str(labels[column])

                # Filter weak or generic explanation keywords
                if words and (
                    shared.data[k] < 0.01
                    or self.common_words[column]
                    or not label.isalpha()
                    or label in GENERIC_WORDS
                ):
                    continue

                result.append(label)

                if len(result) == limit:
                    break

            return result

        return {
            "genres": strongest(
                self.genres,
                self.genre_names,
                3
            ),
            "words": strongest(
                self.text,
                self.words,
                2,
                words=True
            )
        }