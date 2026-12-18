"""NumPy inference for the project's saved word + char_wb TF-IDF / LinearSVC pipelines.

Only load trusted local artifacts. Never deserialize uploaded data.
"""
import re
from collections import Counter
from pathlib import Path

import numpy as np
from joblib.numpy_pickle import NumpyUnpickler


class _Parameters:
    """Container for fitted attributes without importing the training runtime."""


class _Reader(NumpyUnpickler):
    def find_class(self, module, name):
        if (module, name) in {
            ("sklearn.pipeline", "Pipeline"), ("sklearn.pipeline", "FeatureUnion"),
            ("sklearn.feature_extraction.text", "TfidfVectorizer"),
            ("sklearn.feature_extraction.text", "TfidfTransformer"),
            ("sklearn.svm._classes", "LinearSVC"),
        }:
            return _Parameters
        if (module, name) in {
            ("joblib.numpy_pickle", "NumpyArrayWrapper"), ("numpy", "float64"),
            ("numpy", "ndarray"), ("numpy", "dtype"),
            ("numpy._core.multiarray", "scalar"), ("numpy._core.multiarray", "_reconstruct"),
        }:
            return super().find_class(module, name)
        raise ValueError("Unsupported pipeline artifact")


def _tokens(text, vectorizer):
    if vectorizer.analyzer == "word":
        words = re.findall(vectorizer.token_pattern, text)
        yield from words
        yield from (a + " " + b for a, b in zip(words, words[1:]))
    else:
        for word in text.split():
            padded = " " + word + " "
            for size in range(3, 6):
                for i in range(len(padded) - size + 1):
                    yield padded[i:i + size]
                if size >= len(padded):
                    break


class LinearPipeline:
    def __init__(self, path: Path):
        with path.open("rb") as stream:
            pipeline = _Reader(str(path), stream, True).load()
        features, self.classifier = (step for _, step in pipeline.steps)
        self.vectorizers = [v for _, v in features.transformer_list]
        if ([(v.analyzer, v.ngram_range) for v in self.vectorizers] !=
                [("word", (1, 2)), ("char_wb", (3, 5))] or features.transformer_weights):
            raise ValueError("Unsupported feature configuration")
        for v in self.vectorizers:
            if (v.lowercase or v.norm != "l2" or not v.sublinear_tf or not v.use_idf
                    or v.binary or v.stop_words or v.strip_accents or v.tokenizer or v.preprocessor):
                raise ValueError("Unsupported vectorizer configuration")

    def _margins(self, text: str):
        scores = self.classifier.intercept_.copy()
        offset = 0
        for v in self.vectorizers:
            counts = Counter(v.vocabulary_[term] for term in _tokens(text, v) if term in v.vocabulary_)
            if counts:
                indices = np.fromiter(counts, dtype=int)
                weights = (1 + np.log(list(counts.values()))) * v._tfidf.idf_[indices]
                # Each TF-IDF branch is separately normalized before concatenation.
                scores += self.classifier.coef_[:, indices + offset] @ (weights / np.linalg.norm(weights))
            offset += len(v.vocabulary_)
        return scores

    def decision_function(self, texts):
        values = np.array([self._margins(text) for text in texts])
        return values[:, 0] if values.shape[1] == 1 else values

    def predict(self, texts):
        scores = self.decision_function(texts)
        labels = (scores > 0).astype(int) if scores.ndim == 1 else scores.argmax(axis=1)
        return self.classifier.classes_[labels]

