import json

from draft.read import load_head_revision
from review.placement import project_note
from review.selection import resolve_original_selection


def initialize_annotations(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            note_id INTEGER PRIMARY KEY,
            draft_id INTEGER NOT NULL,
            origin_revision INTEGER NOT NULL,
            original TEXT NOT NULL,
            comment TEXT NOT NULL,
            required INTEGER NOT NULL CHECK (required IN (0, 1)),
            result TEXT CHECK (result IN ('confirmed', 'corrected')),
            FOREIGN KEY (draft_id, origin_revision) REFERENCES revisions (draft_id, revision)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS notes_by_draft ON notes (draft_id, note_id)')


def _render_note(row):
    return {
        'note_id': row['note_id'],
        'draft_id': row['draft_id'],
        'original': json.loads(row['original']),
        'comment': row['comment'],
        'required': bool(row['required']),
        'status': 'pending' if row['result'] is None else 'resolved',
        'result': row['result'],
    }


def get_note(db, note_id):
    if type(note_id) is not int or not 0 < note_id <= 2**63 - 1:
        raise ValueError('批注号须为正整数编号')
    row = db.execute('SELECT * FROM notes WHERE note_id = ?', (note_id,)).fetchone()
    if row is None:
        raise KeyError(f'批注 {note_id} 不存在')
    return _render_note(row)


def list_notes(db, draft_id):
    rows = db.execute('SELECT * FROM notes WHERE draft_id = ? ORDER BY note_id', (draft_id,))
    return [_render_note(row) for row in rows]


def submit_note(db, draft_id, base_revision, segment_id, start, end, comment, required=True):
    if not isinstance(comment, str) or not comment.strip():
        raise ValueError('批注意见不能为空')
    if type(required) is not bool:
        raise ValueError('required 须为布尔值')
    original = resolve_original_selection(db, draft_id, base_revision, segment_id, start, end)
    head = load_head_revision(db, draft_id)
    inserted = db.execute(
        '''INSERT INTO notes (draft_id, origin_revision, original, comment, required)
           VALUES (?, ?, ?, ?, ?)''',
        (draft_id, base_revision, json.dumps(original, ensure_ascii=False), comment, required),
    )
    return project_note(get_note(db, inserted.lastrowid), head)
