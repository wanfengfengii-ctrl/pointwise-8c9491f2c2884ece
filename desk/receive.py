from desk.assign import get_shift
from handoff.archive import get_bundle


def initialize_receipts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS receipts (
            receipt_id INTEGER PRIMARY KEY,
            shift_id TEXT NOT NULL REFERENCES shifts (shift_id),
            bundle_id INTEGER NOT NULL REFERENCES bundles (bundle_id),
            UNIQUE (shift_id, bundle_id)
        )
    ''')


def receive_bundle(db, shift_id, bundle_id):
    get_shift(db, shift_id)
    get_bundle(db, bundle_id)
    db.execute(
        '''INSERT INTO receipts (shift_id, bundle_id) VALUES (?, ?)
           ON CONFLICT(shift_id, bundle_id) DO NOTHING''',
        (shift_id, bundle_id),
    )
    row = db.execute(
        'SELECT * FROM receipts WHERE shift_id = ? AND bundle_id = ?', (shift_id, bundle_id)
    ).fetchone()
    return dict(row)


def list_receipts(db, shift_id):
    return [dict(row) for row in db.execute(
        'SELECT * FROM receipts WHERE shift_id = ? ORDER BY receipt_id', (shift_id,)
    )]
