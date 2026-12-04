import json

from citations.errors import CitationConflict
from draft.read import load_head_revision
from draft.revisions import RevisionConflict


POLICIES = ('exact', 'relabel')
DEFAULT_POLICY = 'relabel'


def initialize_citations(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS citations (
            citation_id INTEGER PRIMARY KEY,
            draft_id INTEGER NOT NULL REFERENCES drafts (draft_id),
            original_code TEXT NOT NULL UNIQUE,
            current_epoch INTEGER NOT NULL CHECK (current_epoch > 0),
            old_code_status TEXT NOT NULL,
            occurrence_order TEXT NOT NULL,
            occurrence_sources TEXT NOT NULL
        )
    ''')
    db.execute('CREATE UNIQUE INDEX IF NOT EXISTS citations_unique_draft ON citations (draft_id)')
    db.execute('''
        CREATE TABLE IF NOT EXISTS citation_epochs (
            citation_id INTEGER NOT NULL REFERENCES citations (citation_id),
            epoch INTEGER NOT NULL CHECK (epoch > 0),
            codes TEXT NOT NULL,
            PRIMARY KEY (citation_id, epoch)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS citation_codes (
            short_code TEXT PRIMARY KEY,
            citation_id INTEGER NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS citation_uses (
            citation_id INTEGER NOT NULL,
            bundle_id INTEGER NOT NULL,
            occurrence_id TEXT NOT NULL,
            short_code TEXT NOT NULL,
            PRIMARY KEY (citation_id, bundle_id, occurrence_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS service_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    ''')


def initialize_policy(db, policy):
    row = db.execute("SELECT value FROM service_config WHERE key = 'stale_issue_policy'").fetchone()
    if policy is None:
        if row is None:
            db.execute(
                "INSERT INTO service_config (key, value) VALUES ('stale_issue_policy', ?)",
                (DEFAULT_POLICY,),
            )
        elif row['value'] not in POLICIES:
            raise ValueError('已存引文换号口径无效')
        return
    if policy not in POLICIES:
        raise ValueError(f'引文换号口径须为 {POLICIES} 之一')
    if row is None:
        db.execute(
            "INSERT INTO service_config (key, value) VALUES ('stale_issue_policy', ?)", (policy,)
        )
    elif row['value'] != policy:
        db.execute(
            "UPDATE service_config SET value = ? WHERE key = 'stale_issue_policy'", (policy,)
        )


def get_stale_issue_policy(db):
    row = db.execute("SELECT value FROM service_config WHERE key = 'stale_issue_policy'").fetchone()
    return row['value'] if row is not None else DEFAULT_POLICY


def _positive(value, name):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ValueError(f'{name} 须为正整数编号')
    return value


def _citation_row(db, citation_id):
    _positive(citation_id, '引文组号')
    row = db.execute('SELECT * FROM citations WHERE citation_id = ?', (citation_id,)).fetchone()
    if row is None:
        raise KeyError(f'引文组 {citation_id} 不存在')
    return row


def _next_code(db):
    ordinal = db.execute('SELECT COUNT(*) FROM citation_codes').fetchone()[0] + 1
    while True:
        code = f'Q{ordinal}'
        if db.execute('SELECT 1 FROM citation_codes WHERE short_code = ?', (code,)).fetchone() is None:
            return code
        ordinal += 1


def _reserve_code(db, citation_id):
    code = _next_code(db)
    db.execute(
        'INSERT INTO citation_codes (short_code, citation_id) VALUES (?, ?)',
        (code, citation_id),
    )
    return code


def _epoch_codes(db, citation_id, epoch):
    row = db.execute(
        'SELECT codes FROM citation_epochs WHERE citation_id = ? AND epoch = ?',
        (citation_id, epoch),
    ).fetchone()
    return None if row is None else json.loads(row['codes'])


def _labels(db, citation_id, epoch, sources):
    codes = _epoch_codes(db, citation_id, epoch)
    order = json.loads(
        db.execute('SELECT occurrence_order FROM citations WHERE citation_id = ?', (citation_id,)).fetchone()[
            'occurrence_order'
        ]
    )
    return [
        {'occurrence_id': occurrence_id, 'short_code': codes[occurrence_id], 'source': sources[occurrence_id]}
        for occurrence_id in order
    ]


def _info(db, row):
    codes = _epoch_codes(db, row['citation_id'], row['current_epoch'])
    order = json.loads(row['occurrence_order'])
    sources = json.loads(row['occurrence_sources'])
    return {
        'draft_id': row['draft_id'],
        'citation_id': row['citation_id'],
        'citation_epoch': row['current_epoch'],
        'short_code': row['original_code'],
        'old_code_status': row['old_code_status'],
        'citations': [
            {'occurrence_id': occurrence_id, 'short_code': codes[occurrence_id],
             'source': sources[occurrence_id]}
            for occurrence_id in order
        ],
        'stale_issue_policy': get_stale_issue_policy(db),
    }


def _head_occurrences(head):
    return {
        word['occurrence_id']: word
        for segment in head.segments
        for word in segment['words']
    }


def register_citation(db, draft_id, base_revision, occurrence_ids):
    _positive(draft_id, '稿件号')
    _positive(base_revision, '基础稿次')
    head = load_head_revision(db, draft_id)
    if base_revision != head.revision:
        raise RevisionConflict(head.revision)
    if not isinstance(occurrence_ids, list) or len(occurrence_ids) != 2:
        raise ValueError('引文登记须给出两个原词出现')
    for occurrence_id in occurrence_ids:
        if not isinstance(occurrence_id, str) or not occurrence_id:
            raise ValueError('原词出现编号须为非空字符串')
    if occurrence_ids[0] == occurrence_ids[1]:
        raise ValueError('引文登记须给出两个不同的原词出现')
    occurrences = _head_occurrences(head)
    if any(occurrence_id not in occurrences for occurrence_id in occurrence_ids):
        raise ValueError('登记的原词须出现在当前稿')
    if db.execute('SELECT 1 FROM citations WHERE draft_id = ?', (draft_id,)).fetchone() is not None:
        raise CitationConflict('citation_exists', '该稿件已登记引文组')
    citation_id = db.execute('SELECT COALESCE(MAX(citation_id), 0) + 1 FROM citations').fetchone()[0]
    code = _reserve_code(db, citation_id)
    order = list(occurrence_ids)
    sources = {occurrence_id: occurrences[occurrence_id]['source'] for occurrence_id in order}
    db.execute(
        '''INSERT INTO citations
               (citation_id, draft_id, original_code, current_epoch, old_code_status,
                occurrence_order, occurrence_sources)
           VALUES (?, ?, ?, 1, 'shared', ?, ?)''',
        (citation_id, draft_id, code, json.dumps(order, ensure_ascii=False),
         json.dumps(sources, ensure_ascii=False)),
    )
    db.execute(
        'INSERT INTO citation_epochs (citation_id, epoch, codes) VALUES (?, 1, ?)',
        (citation_id, json.dumps({occurrence_id: code for occurrence_id in order}, ensure_ascii=False)),
    )
    return _info(db, _citation_row(db, citation_id))


def read_citation(db, citation_id=None, short_code=None):
    if citation_id is not None and short_code is not None:
        raise ValueError('查号须择一给出引文组号或短号')
    if short_code is not None:
        if not isinstance(short_code, str) or not short_code:
            raise ValueError('短号须为非空字符串')
        row = db.execute(
            '''SELECT c.* FROM citation_codes AS k
                   JOIN citations AS c ON c.citation_id = k.citation_id
               WHERE k.short_code = ?''',
            (short_code,),
        ).fetchone()
        if row is None:
            raise KeyError(f'短号 {short_code} 不存在')
        return _info(db, row)
    if citation_id is None:
        raise ValueError('查号须给出引文组号或短号')
    return _info(db, _citation_row(db, citation_id))


def split_citation(db, citation_id):
    row = _citation_row(db, citation_id)
    if row['current_epoch'] > 1:
        return _info(db, row)
    order = json.loads(row['occurrence_order'])
    used = {
        item['occurrence_id']
        for item in db.execute(
            '''SELECT occurrence_id FROM citation_uses
               WHERE citation_id = ? AND short_code = ?''',
            (citation_id, row['original_code']),
        )
    }
    used &= set(order)
    if len(used) == 1:
        retained = next(iter(used))
        status = 'retained'
        codes = {retained: row['original_code']}
        for occurrence_id in order:
            if occurrence_id != retained:
                codes[occurrence_id] = _reserve_code(db, citation_id)
    elif not used:
        status = 'retired'
        codes = {occurrence_id: _reserve_code(db, citation_id) for occurrence_id in order}
    else:
        status = 'ambiguous'
        codes = {occurrence_id: _reserve_code(db, citation_id) for occurrence_id in order}
    epoch = row['current_epoch'] + 1
    db.execute(
        'INSERT INTO citation_epochs (citation_id, epoch, codes) VALUES (?, ?, ?)',
        (citation_id, epoch, json.dumps(codes, ensure_ascii=False)),
    )
    db.execute(
        'UPDATE citations SET current_epoch = ?, old_code_status = ? WHERE citation_id = ?',
        (epoch, status, citation_id),
    )
    return _info(db, _citation_row(db, citation_id))


def _present_occurrences(target, order):
    registered = set(order)
    return [
        word['occurrence_id']
        for segment in target.segments
        for word in segment['words']
        if word['occurrence_id'] in registered
    ]


def _word_source(target, occurrence_id, fallback):
    for segment in target.segments:
        for word in segment['words']:
            if word['occurrence_id'] == occurrence_id:
                return word['source']
    return fallback


def validate_citation_request(db, target, citation_id, citation_epoch):
    """Validate the request before the normal issue eligibility is checked."""
    _positive(citation_id, '引文组号')
    if type(citation_epoch) is not int or not 0 < citation_epoch <= 2**63 - 1:
        raise ValueError('引文代次须为正整数')
    row = _citation_row(db, citation_id)
    if row['draft_id'] != target.draft_id:
        raise ValueError('引文组不属于该稿件')
    sources = json.loads(row['occurrence_sources'])
    if _epoch_codes(db, citation_id, citation_epoch) is None:
        raise CitationConflict(
            'invalid_citation_epoch', '引文代次不存在',
            citation_epoch=row['current_epoch'],
            citations=_labels(db, citation_id, row['current_epoch'], sources),
        )
    return row


def apply_citation_issue(db, target, citation_id, citation_epoch):
    """Return manuscript citation fields for an eligible issue (may raise 409)."""
    row = _citation_row(db, citation_id)
    order = json.loads(row['occurrence_order'])
    sources = json.loads(row['occurrence_sources'])
    requested_codes = _epoch_codes(db, citation_id, citation_epoch)
    current_codes = _epoch_codes(db, citation_id, row['current_epoch'])
    present = _present_occurrences(target, order)
    changes = []
    printed_codes = requested_codes
    if citation_epoch != row['current_epoch']:
        differing = [oid for oid in present if requested_codes[oid] != current_codes[oid]]
        if differing:
            if get_stale_issue_policy(db) == 'exact':
                raise CitationConflict(
                    'stale_citation_epoch', '旧代次无法兑现现用标号',
                    citation_epoch=row['current_epoch'],
                    citations=_labels(db, citation_id, row['current_epoch'], sources),
                )
            printed_codes = current_codes
            changes = [
                {'occurrence_id': oid, 'old_short_code': requested_codes[oid],
                 'new_short_code': current_codes[oid]}
                for oid in differing
            ]
    labels = [
        {'occurrence_id': oid, 'short_code': printed_codes[oid],
         'source': _word_source(target, oid, sources[oid])}
        for oid in present
    ]
    return citation_id, labels, changes, {
        oid: printed_codes[oid] for oid in present
    }


def record_citation_uses(db, citation_id, bundle_id, uses):
    for occurrence_id, short_code in uses.items():
        db.execute(
            '''INSERT INTO citation_uses (citation_id, bundle_id, occurrence_id, short_code)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(citation_id, bundle_id, occurrence_id) DO NOTHING''',
            (citation_id, bundle_id, occurrence_id, short_code),
        )
