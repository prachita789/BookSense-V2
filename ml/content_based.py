import pandas as pd

from sklearn.feature_extraction.text import TfidfVectorizer

class ContentBasedRecommender:

    def __init__(self, books):

        self.books_df = pd.DataFrame(books)

        self.prepare_data()

    def prepare_data(self):

        self.books_df['title'] = (
            self.books_df['title']
            .fillna('')
            .astype(str)
        )

        self.books_df['authors'] = (
            self.books_df['authors']
            .fillna('')
            .astype(str)
        )

        self.books_df['categories'] = (
            self.books_df['categories']
            .fillna('')
            .astype(str)
        )

        self.books_df['description'] = (
            self.books_df['description']
            .fillna('')
            .astype(str)
        )

        self.books_df['features'] = (
            self.books_df['title'] + ' ' +
            self.books_df['authors'] + ' ' +
            self.books_df['categories'] + ' ' +
            self.books_df['description']
        )

        self.vectorizer = TfidfVectorizer(
            stop_words='english',
            max_features=10000
        )

        self.feature_matrix = self.vectorizer.fit_transform(
            self.books_df['features']
        )

                # Create a fast lookup for book IDs
        self.id_to_index = {
            int(bid): i
            for i, bid in enumerate(self.books_df["id"])
        }

    def recommend(self, book_id, top_n=5):

        # Find the selected book
        idx = self.id_to_index.get(book_id)

        if idx is None or top_n <= 0:
            return []

        # Get the selected book's TF-IDF vector
        query = self.feature_matrix[idx]

        # Calculate similarity only for the requested book
        # TF-IDF vectors are L2-normalised by default
        scores = (
            self.feature_matrix @ query.T
        ).toarray().ravel()

        # Exclude the selected book itself
        scores[idx] = -1.0

        # Rank books by similarity
        ranked = (-scores).argsort(
            kind="stable"
        )[:top_n]

        # Exclude unrelated books with zero similarity
        similarity_scores = [
            (i, scores[i])
            for i in ranked
            if scores[i] > 0
        ]

        recommended_books = []

        for i, score in similarity_scores:

            book = self.books_df.iloc[i]

            recommended_books.append({
                'id': int(book['id']),
                'title': book['title'],
                'authors': book['authors'],
                'cover_url': book['image'],
                'score': round(float(score), 3)
            })

        return recommended_books