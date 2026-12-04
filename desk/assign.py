from recording.register import get_recording


def initialize_shifts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS shifts (
            shift_id TEXT PRIMARY KEY,
            label TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS claims (
            claim_id INTEGER PRIMARY KEY,
            shift_id TEXT NOT NULL REFERENCES shifts (shift_id),
            recording_id TEXT NOT NULL REFERENCES recordings (recording_id),
            UNIQUE (shift_id, recording_id)
        )
    ''')


def get_shift(db, shift_id):
    if not isinstance(shift_id, str) or not shift_id.strip():
        raise ValueError('班次号须为非空字符串')
    row = db.execute('SELECT * FROM shifts WHERE shift_id = ?', (shift_id,)).fetchone()
    if row is None:
        raise KeyError(f'班次 {shift_id} 不存在')
    return dict(row)


def seed_shifts(db, entries):
    if not isinstance(entries, list):
        raise ValueError('班次配置须为数组')
    added = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError('班次配置项须为对象')
        shift_id = entry.get('shift_id')
        try:
            get_shift(db, shift_id)
        except KeyError:
            label = entry.get('label')
            if not isinstance(label, str) or not label.strip():
                raise ValueError('新增班次须有非空名称')
            db.execute('INSERT INTO shifts (shift_id, label) VALUES (?, ?)', (shift_id, label))
            added.append(shift_id)
    return added


def claim_intake(db, shift_id, recording_id):
    get_shift(db, shift_id)
    get_recording(db, recording_id)
    db.execute(
        '''INSERT INTO claims (shift_id, recording_id) VALUES (?, ?)
           ON CONFLICT(shift_id, recording_id) DO NOTHING''',
        (shift_id, recording_id),
    )
    row = db.execute(
        'SELECT * FROM claims WHERE shift_id = ? AND recording_id = ?', (shift_id, recording_id)
    ).fetchone()
    return dict(row)


def list_claims(db, shift_id):
    return [dict(row) for row in db.execute(
        'SELECT * FROM claims WHERE shift_id = ? ORDER BY claim_id', (shift_id,)
    )]
