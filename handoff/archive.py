import json


def initialize_archive(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS bundles (
            bundle_id INTEGER PRIMARY KEY,
            first_issue_id TEXT NOT NULL UNIQUE,
            draft_id INTEGER NOT NULL,
            revision INTEGER NOT NULL,
            manuscript TEXT NOT NULL,
            FOREIGN KEY (draft_id, revision) REFERENCES revisions (draft_id, revision)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS bundles_by_revision ON bundles (draft_id, revision)')


def store_bundle(db, manuscript):
    # The request holds the write transaction while allocating and inserting the issue number.
    bundle_id = db.execute('SELECT COALESCE(MAX(bundle_id), 0) + 1 FROM bundles').fetchone()[0]
    first_issue_id = f'F{bundle_id}'
    db.execute(
        '''INSERT INTO bundles (bundle_id, first_issue_id, draft_id, revision, manuscript)
           VALUES (?, ?, ?, ?, ?)''',
        (bundle_id, first_issue_id, manuscript['draft_id'], manuscript['revision'],
         json.dumps(manuscript, ensure_ascii=False)),
    )
    return get_bundle(db, bundle_id)


def get_bundle(db, bundle_id):
    if type(bundle_id) is not int or not 0 < bundle_id <= 2**63 - 1:
        raise ValueError('交审号须为正整数编号')
    row = db.execute('SELECT * FROM bundles WHERE bundle_id = ?', (bundle_id,)).fetchone()
    if row is None:
        raise KeyError(f'交审件 {bundle_id} 不存在')
    bundle = dict(row)
    bundle['manuscript'] = json.loads(bundle['manuscript'])
    return bundle


def list_issued_revisions(db, draft_id):
    rows = db.execute(
        'SELECT DISTINCT revision FROM bundles WHERE draft_id = ? ORDER BY revision', (draft_id,)
    )
    return [row['revision'] for row in rows]
