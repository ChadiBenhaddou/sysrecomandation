from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from scipy.sparse import coo_matrix
from collections import defaultdict

from .db import Event, Feedback, Resource
from .recommenders.base import ModelUnavailable
from .recommenders.registry import FAMILIES, REGISTRY, describe
from .recommenders.semantic import encoder
from .recommenders.service import recommend


class Preview(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=12)
    limit: int = Field(default=6, ge=1, le=20)
    parameters: dict = Field(default_factory=dict)

    @field_validator('interests')
    @classmethod
    def valid_interests(cls, values):
        if any(len(v) > 80 or not v.strip() for v in values):
            raise ValueError('Centres d’intérêt invalides')
        return values


def install_recommenders(app, db_session, current_user, visible, public_resource):
    def admin(user=Depends(current_user)):
        if user.role != 'admin':
            raise HTTPException(403, 'Accès administrateur requis')
        return user

    def run(id_, interests, limit, parameters, db, target_user=None):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        resources = list(db.scalars(select(Resource).where(*visible()).limit(5001)))
        popularity_users = defaultdict(set)
        for uid, rid in db.execute(select(Event.user_id, Event.resource_id).where(Event.event_type.in_(['playing', 'heartbeat', 'ended'])).distinct()).all():
            popularity_users[rid].add(uid)
        for uid, rid in db.execute(select(Feedback.user_id, Feedback.resource_id).where((Feedback.favorite.is_(True)) | (Feedback.useful.is_(True))).distinct()).all():
            popularity_users[rid].add(uid)
        counts = {rid: len(users) for rid, users in popularity_users.items()}
        seen = []
        resource_positions = {resource.id: index for index, resource in enumerate(sorted(resources, key=lambda r: r.id))}
        if target_user:
            seen_ids = {rid for (rid,) in db.execute(select(Event.resource_id).where(
                Event.user_id == target_user, Event.event_type.in_(['playing', 'heartbeat', 'ended'])
            ).distinct()).all()}
            seen_ids.update(rid for (rid,) in db.execute(select(Feedback.resource_id).where(
                Feedback.user_id == target_user, (Feedback.favorite.is_(True)) | (Feedback.useful.is_(True))
            )).all())
            seen = [resource_positions[rid] for rid in seen_ids if rid in resource_positions]
        try:
            user_ids = []
            matrix = []
            if target_user and id_ in {'user_cf', 'item_cf', 'svd', 'bpr'}:
                # Ignore pauses/seeks; only actual playback or explicit positive feedback
                # contributes. Aggregate repeated telemetry into bounded preference weights.
                rows = db.execute(select(Event.user_id, Event.resource_id, Event.event_type, func.count()).where(
                    Event.event_type.in_(['playing', 'heartbeat', 'ended'])
                ).group_by(Event.user_id, Event.resource_id, Event.event_type).limit(100000)).all()
                weights = {}
                for uid, rid, event_type, count in rows:
                    weight = {'playing': 0.5, 'heartbeat': 1.0, 'ended': 1.5}[event_type]
                    key = (uid, rid)
                    weights[key] = min(3.0, weights.get(key, 0) + weight * min(count, 2))
                for uid, rid, favorite, useful in db.execute(select(Feedback.user_id, Feedback.resource_id, Feedback.favorite, Feedback.useful)).all():
                    if favorite or useful is True:
                        weights[(uid, rid)] = max(weights.get((uid, rid), 0), 2.0)
                user_ids = sorted({uid for uid, _ in weights} | {target_user})
                user_positions = {uid: index for index, uid in enumerate(user_ids)}
                matrix_rows, matrix_cols, matrix_values = [], [], []
                for (uid, rid), weight in weights.items():
                    if rid in resource_positions:
                        matrix_rows.append(user_positions[uid])
                        matrix_cols.append(resource_positions[rid])
                        matrix_values.append(weight)
                matrix = coo_matrix((matrix_values, (matrix_rows, matrix_cols)), shape=(len(user_ids), len(resource_positions))).tocsr()
            result = recommend(id_, resources, interests, counts, limit, parameters,
                               user_ids=user_ids, interactions=matrix, target_user=target_user, seen=seen)
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))
        except ValueError as error:
            raise HTTPException(422, str(error))
        ranked = result.pop('ranked')
        result['items'] = [{**public_resource(r), 'score': score, 'reason': result['reason']} for r, score in ranked]
        return result

    @app.get('/algorithms')
    def available(user=Depends(current_user)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/recommendations')
    def recommendations(algorithm: str = 'tfidf', limit: int = Query(6, ge=1, le=20), user=Depends(current_user), db=Depends(db_session)):
        return run(algorithm, user.interests, limit, {}, db, user.id)

    @app.get('/admin/algorithms')
    def catalogue(user=Depends(admin)):
        return {'families': FAMILIES, 'algorithms': [describe(row) for row in REGISTRY.values()]}

    @app.get('/admin/algorithms/{id_}')
    def detail(id_: str, user=Depends(admin)):
        if id_ not in REGISTRY:
            raise HTTPException(404, 'Algorithme inconnu')
        return describe(REGISTRY[id_], include_source=True)

    @app.post('/admin/algorithms/{id_}/preview')
    def preview(id_: str, data: Preview, user=Depends(admin), db=Depends(db_session)):
        return run(id_, data.interests, data.limit, data.parameters, db)

    @app.post('/admin/semantic-model/prepare')
    def prepare(user=Depends(admin)):
        try:
            return encoder.prepare()
        except ModelUnavailable as error:
            raise HTTPException(503, str(error))

    @app.get('/admin/semantic-model')
    def model_status(user=Depends(admin)):
        return encoder.status()
