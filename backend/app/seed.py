import json
import os
import uuid
from pathlib import Path

from pwdlib import PasswordHash
from sqlalchemy import select

from .db import Course, Resource, User

CATALOG = Path(__file__).parent / 'data' / 'catalog.json'

RESOURCES = [
    ('video-1', 'Observer une vidéo, comprendre les signaux', 'Vidéo de démonstration : utilisez lecture, pause et retours arrière pour explorer la collecte.', 'Analyse des interactions', 'Débutant', 'video', 596.5, 'https://archive.org/download/BigBuckBunny_328/BigBuckBunny_512kb.mp4', ['interactions', 'vidéo', 'engagement']),
    ('video-2', 'Expérimenter les parcours de lecture', 'Deuxième média de démonstration pour comparer les sessions et les recommandations.', 'Expérimentation', 'Débutant', 'video', 653.8, 'https://archive.org/download/ElephantsDream/ed_1024_512kb.mp4', ['expérience', 'vidéo', 'parcours']),
    ('file-1', 'Introduction aux systèmes de recommandation', 'Article de référence sur le filtrage collaboratif. Document public en anglais.', 'Recommandation', 'Intermédiaire', 'file', 0, 'https://files.grouplens.org/papers/GroupLens-1994.pdf', ['recommandation', 'collaboratif', 'évaluation']),
]


def sync_password(user, password):
    """Keep the stored hash in line with the password configured in .env."""
    hasher = PasswordHash.recommended()
    try:
        matches = hasher.verify(password, user.password_hash)
    except Exception:
        matches = False
    if not matches:
        user.password_hash = hasher.hash(password)


def seed_catalog(db, path=CATALOG):
    """Insert the public MIT OCW catalogue (scripts/build_catalog.py); existing rows are left untouched."""
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding='utf-8'))
    for c in data['courses']:
        if not db.get(Course, c['id']):
            db.add(Course(id=c['id'], title=c['title'], description=c['description']))
    db.flush()
    fields = ('title', 'description', 'topic', 'level', 'kind', 'duration', 'url', 'tags', 'course_id')
    for r in data['resources']:
        if not db.get(Resource, r['id']):
            db.add(Resource(id=r['id'], **{k: r[k] for k in fields}))


def seed(db):
    email, password = os.getenv('DEMO_EMAIL'), os.getenv('DEMO_PASSWORD')
    if email and password:
        if len(password) < 12:
            raise ValueError('DEMO_PASSWORD doit contenir au moins 12 caractères')
        demo = db.scalar(select(User).where(User.email == email.lower()))
        if demo:
            sync_password(demo, password)
        else:
            db.add(User(id=str(uuid.uuid4()), email=email.lower(), password_hash=PasswordHash.recommended().hash(password), interests=[]))
    for id_, title, description, topic, level, kind, duration, url, tags in RESOURCES:
        if not db.get(Resource, id_):
            db.add(Resource(id=id_, title=title, description=description, topic=topic, level=level, kind=kind, duration=duration, url=url, tags=tags))
    if os.getenv('SEED_CATALOG', '').lower() in ('1', 'true', 'yes'):
        seed_catalog(db)
    db.commit()

    admin_email, admin_password = os.getenv('ADMIN_EMAIL'), os.getenv('ADMIN_PASSWORD')
    if admin_email and admin_password:
        if len(admin_password) < 12:
            raise ValueError('ADMIN_PASSWORD doit contenir au moins 12 caractères')
        admin = db.scalar(select(User).where(User.email == admin_email.lower()))
        if not admin:
            admin = User(id=str(uuid.uuid4()), email=admin_email.lower(), password_hash=PasswordHash.recommended().hash(admin_password), interests=[], role='admin')
            db.add(admin)
        else:
            sync_password(admin, admin_password)
        admin.role = 'admin'
        db.commit()
