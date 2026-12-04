import json

from draft.edit import apply_edits
from draft.occurrences import validate_unique_occurrences
from draft.read import load_head_revision


class RevisionConflict(Exception):
    def __init__(self, current_revision):
        super().__init__('写入基础稿次已过期')
        self.current_revision = current_revision


def initialize_revisions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS revisions (
            draft_id INTEGER NOT NULL REFERENCES drafts (draft_id),
            revision INTEGER NOT NULL CHECK (revision > 0),
            layout TEXT NOT NULL,
            PRIMARY KEY (draft_id, revision)
        )
    ''')


def _publish(db, draft_id, revision, segments):
    validate_unique_occurrences(segments)
    db.execute(
        'INSERT INTO revisions (draft_id, revision, layout) VALUES (?, ?, ?)',
        (draft_id, revision, json.dumps(segments, ensure_ascii=False)),
    )
    db.execute('UPDATE drafts SET head_revision = ? WHERE draft_id = ?', (revision, draft_id))
    return {'draft_id': draft_id, 'revision': revision}


def publish_initial_revision(db, draft_id, segments):
    return _publish(db, draft_id, 1, segments)


def save_revision(db, draft_id, base_revision, edits):
    if type(base_revision) is not int or not 0 < base_revision <= 2**63 - 1:
        raise ValueError('基础稿次须为正整数编号')
    head = load_head_revision(db, draft_id)
    if base_revision != head.revision:
        raise RevisionConflict(head.revision)
    revision = head.revision + 1
    segments = apply_edits(head.segments, edits, revision)
    return _publish(db, draft_id, revision, segments)
