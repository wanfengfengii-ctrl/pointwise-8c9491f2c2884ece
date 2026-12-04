import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Revision:
    draft_id: int
    recording_id: str
    revision: int
    segments: list


def _validate_id(value, name):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ValueError(f'{name} 须为正整数编号')


def _revision_from_row(row):
    return Revision(row['draft_id'], row['recording_id'], row['revision'], json.loads(row['layout']))


def load_revision(db, draft_id, revision):
    _validate_id(draft_id, '稿件号')
    _validate_id(revision, '稿次')
    row = db.execute(
        '''SELECT d.draft_id, d.recording_id, r.revision, r.layout
           FROM drafts AS d JOIN revisions AS r ON d.draft_id = r.draft_id
           WHERE d.draft_id = ? AND r.revision = ?''',
        (draft_id, revision),
    ).fetchone()
    if row is None:
        raise KeyError(f'稿件 {draft_id} 的稿次 {revision} 不存在')
    return _revision_from_row(row)


def load_head_revision(db, draft_id):
    _validate_id(draft_id, '稿件号')
    row = db.execute(
        '''SELECT d.draft_id, d.recording_id, r.revision, r.layout
           FROM drafts AS d JOIN revisions AS r
               ON d.draft_id = r.draft_id AND d.head_revision = r.revision
           WHERE d.draft_id = ?''',
        (draft_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f'稿件 {draft_id} 不存在')
    return _revision_from_row(row)


def list_heads_for_recording(db, recording_id):
    rows = db.execute(
        '''SELECT draft_id, head_revision AS revision FROM drafts
           WHERE recording_id = ? ORDER BY draft_id''',
        (recording_id,),
    )
    return [dict(row) for row in rows]


def render_revision(revision):
    return {
        'draft_id': revision.draft_id,
        'recording_id': revision.recording_id,
        'revision': revision.revision,
        'segments': revision.segments,
    }


def read_draft(db, draft_id, revision, read_annotations):
    if revision is None:
        target = load_head_revision(db, draft_id)
    else:
        target = load_revision(db, draft_id, revision)
    view = render_revision(target)
    view['notes'] = read_annotations(db, target)
    return view
