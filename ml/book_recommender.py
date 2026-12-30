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
        metadata = []

        # Process books one at a time
        def descriptions():
            for i, book in enumerate(books):

                gid = book["goodreads_id"]
                title = book["title"]
                text = book["description"] or ""
                # Store metadata for AI Book Finder
                metadata.append((
                    book.get("pages") or 0,
                    book.get("goodreads_rating"),
                ))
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

        # Process descriptions and populate metadata
        self.text = text_vectorizer.fit_transform(descriptions())

        # Reuse trained vectorizer for user queries
        self.vectorizer = text_vectorizer

        # Convert metadata into NumPy arrays
        self.pages, self.ratings = np.asarray(
            metadata,
            dtype=float
        ).T

        self.words = text_vectorizer.get_feature_names_out()

        # Identify words occurring in more than 5% of books
        counts = np.bincount(self.text.indices, minlength=len(self.words))

        self.common_words = counts > max(2, len(self.ids) * 0.05)

        # Keep multi-word genres together
        genre_vectorizer = TfidfVectorizer(token_pattern=r"[^|]+", dtype=np.float32)

        self.genres = genre_vectorizer.fit_transform(genres)
        self.genre_names = genre_vectorizer.get_feature_names_out()
    # ==========================================
    # AI Book Finder
    # ==========================================

    def find_books(self, query, limit=8):

        # Normalize user input
        text = " ".join(query.lower().split())

        # Extract page limit
        pages = re.search(
            r"\b(under|below|up to|less than) (\d{1,6}) pages?\b",
            text,
        )

        # Extract minimum rating
        rating = re.search(
            r"\brated (above|over|at least) (\d+(?:\.\d+)?)\b",
            text,
        )

        # Initially allow every book
        allowed = np.ones(
            len(self.ids),
            dtype=bool
        )

        # Apply page filter
        if pages:

            cap = int(pages[2])

            if pages[1] != "up to":
                cap -= 1

            allowed &= (
                (self.pages > 0)
                & (self.pages <= cap)
            )

            text = text.replace(pages[0], " ")

        # Apply rating filter
        if rating:

            minimum = float(rating[2])

            if not 0 <= minimum <= 5:
                raise ValueError(
                    "Rating must be between 0 and 5."
                )

            if rating[1] == "at least":

                allowed &= self.ratings >= minimum

            else:

                allowed &= self.ratings > minimum

            text = text.replace(rating[0], " ")

        # Identify supported genres
        genre_pattern = (
            r"\b(?:science fiction|historical fiction|fantasy|mystery|"
            r"romance|thriller|horror|adventure|biography|history)\b"
        )

        text = text.replace("\u2019", "'")

        # Detect excluded genres
        negative = re.compile(
            r"\b(?:no|not|without|avoid|except|exclude|"
            r"don't want|do not want)\s+(?:any\s+)?"
            rf"{genre_pattern}(?:\s+(?:or|and|nor)\s+{genre_pattern})*"
        )

        excluded_genres = [
            tag
            for phrase in negative.findall(text)
            for tag in re.findall(genre_pattern, phrase)
        ]

        if excluded_genres:
            mask = np.isin(self.genre_names, excluded_genres)

            allowed &= (
                self.genres @ mask.astype(np.float32)
            ) == 0

            text = negative.sub(" ", text)

        genre = re.search(genre_pattern, text)

        # Apply genre filter
        if genre:

            columns = self.genre_names == genre[0]

            if not columns.any():
                return []

            allowed &= (
                self.genres[:, columns]
                .toarray()
                .ravel() > 0
            )

            text = text.replace(genre[0], " ")

        # ==========================================
        # Extract requested number of books
        # ==========================================

        count_match = re.search(
            r"\b(?:top|best)\s+([0-9]+)\b(?!\.[0-9])"
            r"|(?<![\w.])([0-9]+)\s+(?:(?:top|best)\s+)?"
            r"(?=(?:[a-z-]+\s+){0,2}"
            r"(?:books?|novels?|recommendations?)\b)",
            text,
        )

        if count_match:

            requested = int(
                count_match[1] or count_match[2]
            )

            if requested < 1:

                raise ValueError(
                    "Please request at least one book."
                )

            # Restrict results to the requested count
            limit = min(limit, requested)

            # Remove quantity from the search query
            text = (
                text[:count_match.start()]
                + " "
                + text[count_match.end():]
            )

            # Remove conversational phrases
            text = re.sub(
                r"\b(?:give me|suggest(?: me)?|recommend me|to read)\b",
                " ",
                text,
            )
        # ==========================================
        # Understand natural language requests
        # ==========================================

        text = " ".join(
            text.replace("\u2019", "'").split()
        )

        moods = "sad|down|lonely|stressed|anxious|bored|demotivated"

        # Handle negated emotions
        text = re.sub(
            rf"^(?:i'm not|i am not|i don't feel|i do not feel|not)"
            rf" (?:feeling )?(?:{moods})\b",
            " ",
            text,
        )

        # Identify the reader's current feeling
        state = re.match(
            rf"^(?:(?:i'm|i am|i feel|feeling|"
            rf"i'm feeling|i am feeling) "
            rf"(?:(?:really|very|so) )?"
            rf"({moods})\b|({moods})[.!?]*$)",
            text,
        )

        if state:

            text = text[state.end():]

            # Remove reasons behind the feeling
            text = re.sub(
                r"^\s*because\b.*?(?=[.!?]|\bi (?:want|need)\b|$)",
                " ",
                text,
            )

            text = re.sub(
                r"\b(today|right now|lately)\b",
                " ",
                text,
            )

        # Handle requests to avoid sad stories
        text = re.sub(
            r"\b(?:no|nothing|avoid|don't want|do not want|not)"
            r" (?:to read )?(?:a |anything )?"
            r"(?:sad|tragic|heartbreaking)\b",
            " comforting ",
            text,
        )
                # Identify requests for novels
        wants_novel = re.search(
            r"(?<!graphic )\bnovels?\b",
            text,
        )

        if wants_novel:

            tags = np.isin(
                self.genre_names,
                ["novel", "novels"],
            )

            tagged = (
                self.genres @ tags.astype(np.float32)
            ) > 0

            mentioned = (
                self.text[:, self.words == "novel"]
                .getnnz(axis=1) > 0
            )

            allowed &= tagged | mentioned

        # Remove conversational reading phrases
        text = re.sub(
            r"\b(?:to read|i want to read|i need to read)\b",
            " ",
            text,
        )

        # Remove generic search phrases
        text = re.sub(
            r"\b(i want|i need|show me|recommend|find|please|books?|"
            r"novels?|stor(?:y|ies)|involving|stars?)\b",
            " ",
            text,
        )

        if state:

            text = re.sub(
                r"\b(want|need|read|something)\b",
                " ",
                text,
            )

        # Suggest a reading experience only when
        # the reader hasn't requested a specific one
        if (
            state
            and not genre
            and not self.vectorizer.build_analyzer()(text)
        ):

            mood = state[1] or state[2]

            if mood == "lonely":

                text = "friendship community belonging companionship"

            elif mood == "bored":

                text = "adventure quest exciting discovery"

            elif mood == "demotivated":

                text = "motivation perseverance courage resilience"

            elif mood in ("anxious", "stressed"):

                text = "relaxing gentle cozy lighthearted peaceful"

            else:

                text = "comforting"

        # Expand humour-related search terms
        text = re.sub(
            r"\b(?:make me laugh|laugh|funny)\b",
            " funny comedy hilarious witty ",
            text,
        )

        # Expand comforting reading themes
        if re.search(
            r"\b(?:comforting|uplifting|heartwarming)\b",
            text,
        ):

            text = re.sub(
                r"\b(?:comforting|uplifting|heartwarming)\b",
                " uplifting heartwarming comforting hopeful kindness ",
                text,
            )

            # Avoid explicitly dark genres
            if not genre:

                dark = np.isin(
                    self.genre_names,
                    ["tragedy", "horror", "dark"],
                )

                allowed &= (
                    self.genres @ dark.astype(np.float32)
                ) == 0

        # Convert query to TF-IDF vector
        vector = self.vectorizer.transform([text])

        # Calculate cosine similarity
        if vector.nnz:

            scores = (
                self.text @ vector.T
            ).toarray().ravel()

        # Handle genre-only requests
        elif (
            (genre or count_match or wants_novel or pages or rating or excluded_genres)
            and not self.vectorizer.build_analyzer()(text)
        ):

            scores = np.nan_to_num(self.ratings) + 1

        else:

            return []

        # Remove books that fail the filters
        scores[~allowed] = 0

        # Rank and return matching books
        return self._rank(scores, set(), limit)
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

        # Match preferences using the Mood Filter's genre groups
        from ml.mood_recommender import MOOD_GENRES

        groups = []

        for mood in sorted(set(moods)):
            name = mood.strip().title()
            tags = {name.lower()}

            tags.update(
                g.lower() for g in MOOD_GENRES.get(name, ())
            )

            mask = np.isin(self.genre_names, list(tags))

            if mask.any():
                groups.append(mask)

        if not groups:
            return self._rank(scores, excluded, limit)

        combined = np.logical_or.reduce(groups)

        scores += 0.15 * (
            self.genres @ combined.astype(np.float32)
        )

        # Promote the best eligible match for each preference
        if 1 < len(groups) <= limit:

            leaders = set()

            for mask in groups:

                strength = self.genres @ mask.astype(np.float32)

                matches = np.where(
                    strength > 0,
                    scores,
                    0.0
                )

                leaders.update(
                    self._rank(matches, excluded, 1)
                )

            bonus = scores.max() + 1.0

            for gid in leaders:
                scores[self.lookup[gid]] += bonus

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
