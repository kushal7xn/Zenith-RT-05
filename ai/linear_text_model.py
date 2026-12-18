"""Pure NumPy + SciPy sparse TF-IDF + Balanced L2-SVM (Squared Hinge) classifier.

Replaces scikit-learn estimators with an identical mathematical formulation
(word 1-2 TF-IDF + char_wb 3-5 TF-IDF + channel/rating metadata + One-vs-Rest
L2-regularized squared-hinge SVM solved via L-BFGS-B), avoiding any dependency
on sklearn compiled extensions.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import minimize


def _sublinear_l2_tfidf(
    token_lists: list[list[str]],
    min_df: int,
    max_features: int | None = None,
    vocab: dict[str, int] | None = None,
    idf: np.ndarray | None = None,
) -> tuple[sparse.csr_matrix, dict[str, int], np.ndarray]:
    """Build CSR sublinear-TF IDF L2-normalized matrix."""
    n_docs = len(token_lists)
    if vocab is None or idf is None:
        df_counter: Counter[str] = Counter()
        for toks in token_lists:
            if toks:
                df_counter.update(set(toks))
        kept = [(tok, df) for tok, df in df_counter.items() if df >= min_df]
        if max_features is not None and len(kept) > max_features:
            kept.sort(key=lambda x: (-x[1], x[0]))
            kept = kept[:max_features]
        else:
            kept.sort(key=lambda x: x[0])
        vocab = {tok: idx for idx, (tok, _) in enumerate(kept)}
        dfs = np.array([df for _, df in kept], dtype=np.float64)
        idf = np.log((1.0 + n_docs) / (1.0 + dfs)) + 1.0

    rows, cols, vals = [], [], []
    for r_idx, toks in enumerate(token_lists):
        if not toks:
            continue
        counts = Counter(toks)
        for tok, cnt in counts.items():
            c_idx = vocab.get(tok)
            if c_idx is not None:
                rows.append(r_idx)
                cols.append(c_idx)
                vals.append((1.0 + np.log(cnt)) * idf[c_idx])

    mat = sparse.csr_matrix((vals, (rows, cols)), shape=(n_docs, len(vocab)), dtype=np.float64)
    if mat.nnz > 0:
        row_norms = np.sqrt(mat.multiply(mat).sum(axis=1)).A1
        row_norms[row_norms == 0.0] = 1.0
        inv = sparse.diags(1.0 / row_norms)
        mat = inv @ mat
    return mat, vocab, idf


@lru_cache(maxsize=8192)
def _word_ngrams(text: str) -> tuple[str, ...]:
    words = text.split()
    if len(words) <= 1:
        return tuple(words)
    return tuple(words + [f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)])


@lru_cache(maxsize=8192)
def _char_wb_ngrams(text: str, min_n: int = 3, max_n: int = 5) -> tuple[str, ...]:
    out: list[str] = []
    append = out.append
    for w in text.split():
        padded = f" {w} "
        L = len(padded)
        for n in range(min_n, max_n + 1):
            if L >= n:
                for i in range(L - n + 1):
                    append(padded[i : i + n])
    return tuple(out)


def pretokenize_texts(texts) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]]]:
    """Tokenize word (1-2) and char_wb (3-5) n-grams once for reuse across models."""
    s_list = pd.Series(texts).fillna("kwempty").astype(str).tolist()
    word_toks = [_word_ngrams(t) for t in s_list]
    char_toks = [_char_wb_ngrams(t, 3, 5) for t in s_list]
    return word_toks, char_toks


class SparseTextMetadataVectorizer:
    """Word (1-2) + Char-wb (3-5) TF-IDF + Channel One-Hot + Rating Scaler."""

    def __init__(
        self,
        word_min_df: int = 2,
        char_min_df: int = 3,
        char_max_features: int = 200_000,
        meta_weight: float = 0.35,
    ):
        self.word_min_df = word_min_df
        self.char_min_df = char_min_df
        self.char_max_features = char_max_features
        self.meta_weight = meta_weight
        self.word_vocab_: dict[str, int] = {}
        self.word_idf_: np.ndarray = np.array([])
        self.char_vocab_: dict[str, int] = {}
        self.char_idf_: np.ndarray = np.array([])
        self.channels_: list[str] = []
        self.rating_mean_: float = 3.0
        self.rating_std_: float = 1.0

    def _extract_meta(self, df: pd.DataFrame, fit: bool) -> sparse.csr_matrix:
        n = len(df)
        ch = (
            df["channel"].fillna("unknown").astype(str).str.strip().str.lower()
            if "channel" in df.columns
            else pd.Series(["unknown"] * n, index=df.index)
        )
        if fit:
            self.channels_ = sorted(ch.unique().tolist())
        ch_idx = {c: i for i, c in enumerate(self.channels_)}

        ratings = (
            pd.to_numeric(df["rating"], errors="coerce")
            if "rating" in df.columns
            else pd.Series([np.nan] * n, index=df.index)
        )
        valid_r = ratings.dropna()
        if fit:
            self.rating_mean_ = float(valid_r.mean()) if len(valid_r) else 3.0
            std = float(valid_r.std()) if len(valid_r) > 1 else 1.0
            self.rating_std_ = std if std > 1e-6 else 1.0

        n_ch = len(self.channels_)
        rows, cols, vals = [], [], []
        w = self.meta_weight
        for i, (c_val, r_val) in enumerate(zip(ch.tolist(), ratings.tolist())):
            ci = ch_idx.get(c_val)
            if ci is not None:
                rows.append(i)
                cols.append(ci)
                vals.append(w)
            if pd.isna(r_val):
                rows.append(i)
                cols.append(n_ch + 1)
                vals.append(w)
            else:
                scaled = (float(r_val) - self.rating_mean_) / self.rating_std_
                rows.append(i)
                cols.append(n_ch)
                vals.append(w * scaled)
        return sparse.csr_matrix((vals, (rows, cols)), shape=(n, n_ch + 2), dtype=np.float64)

    def fit_transform(self, df: pd.DataFrame) -> sparse.csr_matrix:
        texts = df["model_text"].fillna("kwempty").astype(str).tolist()
        word_toks = [_word_ngrams(t) for t in texts]
        char_toks = [_char_wb_ngrams(t, 3, 5) for t in texts]

        xw, self.word_vocab_, self.word_idf_ = _sublinear_l2_tfidf(word_toks, self.word_min_df)
        xc, self.char_vocab_, self.char_idf_ = _sublinear_l2_tfidf(
            char_toks, self.char_min_df, max_features=self.char_max_features
        )
        xm = self._extract_meta(df, fit=True)
        return sparse.hstack([xw, xc, xm], format="csr")

    def transform_pretokenized(self, df: pd.DataFrame, word_toks, char_toks) -> sparse.csr_matrix:
        xw, _, _ = _sublinear_l2_tfidf(word_toks, self.word_min_df, vocab=self.word_vocab_, idf=self.word_idf_)
        xc, _, _ = _sublinear_l2_tfidf(char_toks, self.char_min_df, vocab=self.char_vocab_, idf=self.char_idf_)
        xm = self._extract_meta(df, fit=False)
        return sparse.hstack([xw, xc, xm], format="csr")

    def transform(self, df: pd.DataFrame) -> sparse.csr_matrix:
        word_toks, char_toks = pretokenize_texts(df["model_text"])
        return self.transform_pretokenized(df, word_toks, char_toks)


def _fit_binary_l2_svm(X: sparse.csr_matrix, y_bin: np.ndarray, sample_weight: np.ndarray, C: float, max_iter: int = 200) -> tuple[np.ndarray, float]:
    """Solve 0.5*||w||^2 + C * sum_i s_i * max(0, 1 - y_i*(X_i w + b))^2 via L-BFGS-B."""
    n_features = X.shape[1]
    theta0 = np.zeros(n_features + 1, dtype=np.float64)

    def obj_grad(theta: np.ndarray):
        w = theta[:-1]
        b = theta[-1]
        raw = X @ w + b
        margins = y_bin * raw
        hinge = np.maximum(0.0, 1.0 - margins)
        active = hinge > 0.0
        loss = 0.5 * float(np.dot(w, w)) + C * float(np.dot(sample_weight, hinge * hinge))
        if not np.any(active):
            grad = np.zeros_like(theta)
            grad[:-1] = w
            return loss, grad
        coeff = np.zeros_like(hinge)
        coeff[active] = -2.0 * C * sample_weight[active] * y_bin[active] * hinge[active]
        grad_w = w + (X.T @ coeff)
        grad_b = float(np.sum(coeff))
        grad = np.empty_like(theta)
        grad[:-1] = grad_w
        grad[-1] = grad_b
        return loss, grad

    res = minimize(obj_grad, theta0, method="L-BFGS-B", jac=True, options={"maxiter": max_iter, "ftol": 1e-7})
    return res.x[:-1], float(res.x[-1])


class LinearTextPipeline:
    """Drop-in replacement for sklearn Pipeline(Tfidf + LinearSVC)."""

    def __init__(self, C: float = 1.0, meta_weight: float = 0.35, max_iter: int = 200):
        self.C = C
        self.meta_weight = meta_weight
        self.max_iter = max_iter
        self.vectorizer = SparseTextMetadataVectorizer(meta_weight=meta_weight)
        self.classes_: np.ndarray = np.array([])
        self.coef_: np.ndarray = np.array([])
        self.intercept_: np.ndarray = np.array([])

    def fit(self, X_df: pd.DataFrame, y) -> "LinearTextPipeline":
        y_arr = np.asarray(y)
        self.classes_, y_idx = np.unique(y_arr, return_inverse=True)
        X = self.vectorizer.fit_transform(X_df)

        n_samples = len(y_arr)
        n_classes = len(self.classes_)
        counts = np.bincount(y_idx)

        if n_classes == 2:
            # Binary balanced weights: n / (2 * count_c)
            y_bin = np.where(y_idx == 1, 1.0, -1.0)
            w_pos = n_samples / (2.0 * counts[1])
            w_neg = n_samples / (2.0 * counts[0])
            sw = np.where(y_idx == 1, w_pos, w_neg)
            w, b = _fit_binary_l2_svm(X, y_bin, sw, C=self.C, max_iter=self.max_iter)
            self.coef_ = w[None, :]
            self.intercept_ = np.array([b], dtype=np.float64)
            return self

        coefs = np.zeros((n_classes, X.shape[1]), dtype=np.float64)
        intercepts = np.zeros(n_classes, dtype=np.float64)
        for c in range(n_classes):
            is_pos = y_idx == c
            y_bin = np.where(is_pos, 1.0, -1.0)
            n_pos = max(1, int(counts[c]))
            # Match liblinear OvR balanced SVM: boost positive class by n/(K*n_pos), keep negative at 1.0
            w_pos = n_samples / (n_classes * n_pos)
            sw = np.where(is_pos, w_pos, 1.0)
            w, b = _fit_binary_l2_svm(X, y_bin, sw, C=self.C, max_iter=self.max_iter)
            coefs[c] = w
            intercepts[c] = b

        self.coef_ = coefs
        self.intercept_ = intercepts
        return self

    def _ensure_df(self, X) -> pd.DataFrame:
        if isinstance(X, pd.DataFrame):
            return X
        return pd.DataFrame({"model_text": pd.Series(X).fillna("kwempty").astype(str)})

    def decision_function(self, X_df, pretokenized=None) -> np.ndarray:
        df = self._ensure_df(X_df)
        if pretokenized is not None:
            X = self.vectorizer.transform_pretokenized(df, pretokenized[0], pretokenized[1])
        else:
            X = self.vectorizer.transform(df)
        scores = X @ self.coef_.T + self.intercept_
        if len(self.classes_) == 2:
            return scores[:, 0]
        return scores

    def predict(self, X_df, pretokenized=None) -> np.ndarray:
        scores = self.decision_function(X_df, pretokenized=pretokenized)
        if scores.ndim == 1:
            idx = (scores > 0.0).astype(int)
        else:
            idx = np.argmax(scores, axis=1)
        return self.classes_[idx]


# ------------------------------------------------------------------ CV & metrics
def stratified_kfold_indices(y, n_splits: int = 5, seed: int = 42) -> list[tuple[np.ndarray, np.ndarray]]:
    rng = np.random.default_rng(seed)
    y_arr = np.asarray(y)
    folds = [[] for _ in range(n_splits)]
    for cls in np.unique(y_arr):
        idx = np.where(y_arr == cls)[0]
        rng.shuffle(idx)
        for i, row_idx in enumerate(idx):
            folds[i % n_splits].append(int(row_idx))
    all_idx = set(range(len(y_arr)))
    splits = []
    for k in range(n_splits):
        val = np.array(sorted(folds[k]), dtype=int)
        trn = np.array(sorted(all_idx - set(folds[k])), dtype=int)
        splits.append((trn, val))
    return splits


def group_kfold_indices(groups, n_splits: int = 5) -> list[tuple[np.ndarray, np.ndarray]]:
    g_arr = np.asarray(groups)
    uniq = sorted(np.unique(g_arr).tolist())
    fold_groups = [set() for _ in range(n_splits)]
    for i, g in enumerate(uniq):
        fold_groups[i % n_splits].add(g)
    splits = []
    for k in range(n_splits):
        val_mask = np.isin(g_arr, list(fold_groups[k]))
        splits.append((np.where(~val_mask)[0], np.where(val_mask)[0]))
    return splits


def f1_metrics(y_true, y_pred) -> tuple[float, float, dict]:
    yt = np.asarray(y_true)
    yp = np.asarray(y_pred)
    labels = np.unique(yt)
    per_cls = {}
    weights = []
    scores = []
    for c in labels:
        tp = int(np.sum((yt == c) & (yp == c)))
        fp = int(np.sum((yt != c) & (yp == c)))
        fn = int(np.sum((yt == c) & (yp != c)))
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        sup = int(np.sum(yt == c))
        per_cls[c] = {"precision": prec, "recall": rec, "f1": f1, "support": sup}
        scores.append(f1)
        weights.append(sup)
    macro = float(np.mean(scores)) if scores else 0.0
    weighted = float(np.average(scores, weights=weights)) if sum(weights) else 0.0
    return macro, weighted, per_cls
