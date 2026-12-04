import json
from dataclasses import asdict

from recording.windows import validate_named_windows


class RecordingExists(Exception):
    pass


def initialize_recordings(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS recordings (
            recording_id TEXT PRIMARY KEY,
            duration_ms INTEGER NOT NULL CHECK (duration_ms > 0),
            source TEXT NOT NULL,
            windows TEXT NOT NULL
        )
    ''')


def get_recording(db, recording_id):
    if not isinstance(recording_id, str) or not recording_id.strip():
        raise ValueError('录音号须为非空字符串')
    row = db.execute(
        'SELECT * FROM recordings WHERE recording_id = ?', (recording_id,)
    ).fetchone()
    if row is None:
        raise KeyError(f'录音 {recording_id} 不存在')
    recording = dict(row)
    recording['windows'] = json.loads(recording['windows'])
    return recording


def register_recording(db, recording_id, duration_ms, source, windows):
    if not isinstance(recording_id, str) or not recording_id.strip():
        raise ValueError('录音号须为非空字符串')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('录音须有非空来源')
    checked = validate_named_windows(duration_ms, windows)
    checked_windows = {name: asdict(span) for name, span in checked.items()}
    inserted = db.execute(
        '''INSERT INTO recordings (recording_id, duration_ms, source, windows)
           VALUES (?, ?, ?, ?) ON CONFLICT(recording_id) DO NOTHING''',
        (recording_id, duration_ms, source, json.dumps(checked_windows, ensure_ascii=False)),
    )
    if inserted.rowcount == 0:
        raise RecordingExists(f'录音 {recording_id} 已登记')
    return get_recording(db, recording_id)
