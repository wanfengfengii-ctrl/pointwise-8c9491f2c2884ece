from dataclasses import asdict
from itertools import count

from draft.occurrences import new_occurrence
from draft.revisions import publish_initial_revision
from recording.register import get_recording
from recording.source import resolve_source


def initialize_drafts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS drafts (
            draft_id INTEGER PRIMARY KEY,
            recording_id TEXT NOT NULL REFERENCES recordings (recording_id),
            head_revision INTEGER,
            FOREIGN KEY (draft_id, head_revision) REFERENCES revisions (draft_id, revision)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS drafts_by_recording ON drafts (recording_id, draft_id)')


def _initial_segments(db, recording_id, segments):
    if not isinstance(segments, list) or not segments:
        raise ValueError('初稿须有有序段数组')
    used_ids = set()
    ordinals = count(1)
    layout = []
    for segment in segments:
        if not isinstance(segment, dict) or set(segment) != {'segment_id', 'source', 'words'}:
            raise ValueError('每段须有 segment_id、source 和 words')
        segment_id = segment['segment_id']
        if not isinstance(segment_id, str) or not segment_id.strip() or segment_id in used_ids:
            raise ValueError('段号须为不重复的非空字符串')
        if not isinstance(segment['words'], list):
            raise ValueError('段词须为数组')
        source = asdict(resolve_source(db, recording_id, segment['source']))
        words = [asdict(new_occurrence(1, next(ordinals), text, source)) for text in segment['words']]
        layout.append({'segment_id': segment_id, 'source': source, 'words': words})
        used_ids.add(segment_id)
    return layout


def create_draft(db, recording_id, segments):
    get_recording(db, recording_id)
    layout = _initial_segments(db, recording_id, segments)
    row = db.execute('INSERT INTO drafts (recording_id) VALUES (?)', (recording_id,))
    return publish_initial_revision(db, row.lastrowid, layout)
