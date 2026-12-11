"""Collaborative recommenders trained from weighted implicit events.

The interaction matrix is assembled outside the request-facing algorithm and is
bounded by the active catalogue. Scores are ranking signals, not probabilities.
"""
import numpy as np
from scipy.sparse import csr_matrix, issparse
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics.pairwise import cosine_similarity

from .base import Context, Ranking


def _matrix(context):
    if context.interactions is None or (not issparse(context.interactions) and len(context.interactions) == 0):
        return None
    matrix = context.interactions if issparse(context.interactions) else csr_matrix(np.asarray(context.interactions, dtype=np.float32))
    return matrix.tocsr() if matrix.ndim == 2 and matrix.shape[1] == len(context.ids) else None


def _cold(context, limit):
    scores = np.asarray(context.popularity, dtype=float)
    seen = set(context.seen)
    order = [i for i in sorted(range(len(context.ids)), key=lambda i: (-scores[i], context.ids[i])) if i not in seen][:limit]
    return Ranking(order, [float(scores[i]) for i in order], 'popular', 'Données collaboratives insuffisantes ou limite de calcul atteinte : repli vers la popularité.', {'training_users': len(context.user_ids), 'popularity_signal_sum': int(scores.sum())})


class UserCF:
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        matrix = _matrix(context)
        if matrix is None or context.target_user not in context.user_ids or matrix.nnz < 2:
            return _cold(context, limit)
        user_index = context.user_ids.index(context.target_user)
        similarities = cosine_similarity(matrix[user_index:user_index + 1], matrix)[0]
        similarities[user_index] = 0
        k = min(int(parameters.get('neighbors', 20)), len(similarities))
        neighbors = np.argsort(-similarities)[:k]
        weights = np.maximum(similarities[neighbors], 0)
        if not np.any(weights):
            return _cold(context, limit)
        scores = np.asarray((weights[:, None] * matrix[neighbors].toarray()).sum(axis=0)).ravel() / (weights.sum() + 1e-9)
        return _rank_scores(context, scores, limit, 'user_cf', {'neighbors_used': int(np.count_nonzero(weights))})


class ItemCF:
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        matrix = _matrix(context)
        if matrix is None or context.target_user not in context.user_ids or matrix.nnz < 2:
            return _cold(context, limit)
        row = matrix[context.user_ids.index(context.target_user)]
        if row.nnz == 0:
            return _cold(context, limit)
        similarities = cosine_similarity(matrix.T)
        scores = np.asarray(row @ similarities).ravel()
        scores /= np.maximum((row > 0).sum(), 1)
        return _rank_scores(context, scores, limit, 'item_cf', {'similarity': 'cosine'})


class MatrixFactorization:
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        matrix = _matrix(context)
        if matrix is None or matrix.shape[0] < 2 or matrix.shape[1] < 2 or matrix.nnz < 3 or context.target_user not in context.user_ids:
            return _cold(context, limit)
        user_index = context.user_ids.index(context.target_user)
        factors = min(int(parameters.get('factors', 8)), min(matrix.shape) - 1)
        if factors < 1:
            return _cold(context, limit)
        model = TruncatedSVD(n_components=factors, n_iter=7, random_state=17)
        latent = model.fit_transform(matrix)
        scores = latent[user_index] @ model.components_
        return _rank_scores(context, scores, limit, 'svd', {'factors': factors, 'explained_variance': round(float(model.explained_variance_ratio_.sum()), 5)})


class BPR:
    """Small, deterministic pairwise implicit factor model trained at request time."""
    def rank(self, context: Context, limit: int, parameters: dict) -> Ranking:
        matrix = _matrix(context)
        if matrix is None or context.target_user not in context.user_ids or matrix.nnz < 3 or matrix.shape[0] > 2000 or matrix.shape[1] > 1000:
            return _cold(context, limit)
        dense = matrix.toarray()
        positives = [(u, i) for u in range(dense.shape[0]) for i in np.flatnonzero(dense[u])]
        if not positives:
            return _cold(context, limit)
        k = int(parameters.get('factors', 8)); epochs = int(parameters.get('epochs', 8))
        # Keep the online educational preview bounded; larger training belongs in a job.
        if len(positives) * epochs > 200_000:
            return _cold(context, limit)
        rng = np.random.default_rng(23)
        users = rng.normal(0, .08, (matrix.shape[0], k)); items = rng.normal(0, .08, (matrix.shape[1], k))
        lr, reg = .025, .002
        for _ in range(epochs):
            for u, positive in positives:
                negatives = np.flatnonzero(dense[u] == 0)
                if not len(negatives):
                    continue
                negative = int(rng.choice(negatives)); diff = items[positive] - items[negative]
                gradient = 1 / (1 + np.exp(np.clip(users[u] @ diff, -20, 20)))
                old_user = users[u].copy()
                users[u] += lr * (gradient * diff - reg * users[u])
                items[positive] += lr * (gradient * old_user - reg * items[positive])
                items[negative] += lr * (-gradient * old_user - reg * items[negative])
        user_index = context.user_ids.index(context.target_user)
        return _rank_scores(context, users[user_index] @ items.T, limit, 'bpr', {'factors': k, 'epochs': epochs, 'training_pairs': len(positives)})


def _rank_scores(context, scores, limit, name, metadata):
    scores = np.asarray(scores, dtype=float)
    scores[~np.isfinite(scores)] = 0
    order = sorted(range(len(context.ids)), key=lambda i: (-scores[i], context.ids[i]))
    seen = set(context.seen)
    order = [i for i in order if i not in seen][:limit]
    if not order:
        return _cold(context, limit)
    return Ranking(order, [float(scores[i]) for i in order], name, 'Classé à partir des interactions implicites pondérées.', metadata)
