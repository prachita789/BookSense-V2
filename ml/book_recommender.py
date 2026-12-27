import json
import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from ml.description_cleaner import clean_description
from utils.author_utils import author_key

# Exclude generic words from recommendation explanations
GENERIC_WORDS = {
    "acclaimed",
    "author",
    "book",
    "books",
    "boy",
    "character",
    "characters",
    "course",
    "easy",
    "edition",
    "girl",
    "group",
    "literature",
    "novel",
    "publisher",
    "really",
    "story",
    "suddenly",
    "written",
}


# Identify sample editions and book collections
COLLECTION = re.compile(
    r"\b(sampler|box(?:ed)?\s*set|omnibus)\b| / .+ / |#\d+\s*[-\u2013]\s*\d+",
    re.IGNORECASE,
)

SERIES_BUNDLE = re.compile(
    r"\b(?:entire|complete)\s+(?:series|saga|trilogy)\s+"
    r"(?:on audio(?:book)?s?|on CDs?|in one (?:volume|collection|book))\b",
    re.IGNORECASE,
)


class BookRecommender:

    def __init__(self, books):

        self.ids = []
        self.lookup = {}
        self.keys = []
        self.skip = set()
        genres = []

        # Process books one at a time
        def descriptions():
            for i, book in enumerate(books):

                gid = book["goodreads_id"]
                title = book["title"]
                text = book["description"] or ""

                self.ids.append(gid)
                self.lookup[gid] = i

                # Normalize titles and author names
                self.keys.append((
                    re.sub(r"\W+", " ", title.casefold()).strip(),
                    author_key(book["authors"]),
                ))

                # Exclude collections and sample editions
                if COLLECTION.search(title) or SERIES_BUNDLE.search(text):
                    self.skip.add(i)

                # Preserve multi-word genres
                tags = json.loads(book["genres"] or "[]") or []
                genres.append("|".join(tags))

                yield clean_description(text)

        # Convert descriptions into TF-IDF vectors
        text_vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=50000,
            sublinear_tf=True,
            dtype=np.float32,
        )

        self.text = text_vectorizer.fit_transform(descriptions())
        self.words = text_vectorizer.get_feature_names_out()

        # Identify words occurring in more than 5% of books
        counts = np.bincount(self.text.indices, minlength=len(self.words))

        self.common_words = counts > max(2, len(self.ids) * 0.05)

        # Keep multi-word genres together
        genre_vectorizer = TfidfVectorizer(token_pattern=r"[^|]+", dtype=np.float32)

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
        scores = (0.7 * text + 0.3 * genres).toarray().ravel()

        return self._rank(scores, {goodreads_id}, limit)

    def recommend_for_user(self, preferred_ids, ratings, moods, saved_ids, limit=8):

        preferred = {int(gid) for gid in preferred_ids}
        excluded = preferred | set(ratings) | set(saved_ids)

        weights = np.zeros(len(self.ids), dtype=np.float32)

        # Build the reader profile
        for gid in preferred:
            if gid in self.lookup:
                weights[self.lookup[gid]] = 1.0

        # Apply explicit rating preferences
        for gid, rating in ratings.items():
            if gid in self.lookup:
                weights[self.lookup[gid]] = (float(rating) - 3.0) / 2.0

        def similarity(matrix):
            profile = matrix.T @ weights
            norm = np.linalg.norm(profile)

            if norm:
                profile /= norm

            return matrix @ profile

        scores = np.zeros(len(self.ids), dtype=np.float32)

        if weights.any():
            scores += 0.7 * similarity(self.text)
            scores += 0.3 * similarity(self.genres)

        # Apply reading mood preferences
        tags = {m.strip().lower() for m in moods}

        if "thoughtful" in tags:
            tags.update({"philosophy", "literary fiction", "psychology"})

        mask = np.isin(self.genre_names, list(tags))

        if mask.any():
            scores += 0.15 * (self.genres @ mask.astype(np.float32))

        return self._rank(scores, excluded, limit)

    def _rank(self, scores, excluded, limit):

        if limit <= 0:
            return []

        seen = {self.keys[self.lookup[gid]] for gid in excluded if gid in self.lookup}
        counts = Counter()
        results = []

        # Rank books by similarity
        for j in np.argsort(-scores, kind="stable"):

            if scores[j] <= 0:
                break

            key = self.keys[j]
            author = key[1]

            # Avoid duplicates and excessive author repetition
            if j in self.skip or key in seen or (author and counts[author] >= 2):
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

            order = np.argsort(-shared.data, kind="stable")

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
            "genres": strongest(self.genres, self.genre_names, 3),
            "words": strongest(self.text, self.words, 2, words=True),
        }
