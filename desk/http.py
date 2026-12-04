import argparse
import json
import sqlite3
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

from citations.errors import CitationConflict
from citations.service import (
    initialize_citations,
    initialize_policy,
    read_citation,
    register_citation,
    split_citation,
)
from desk.assign import claim_intake, initialize_shifts, seed_shifts
from desk.history import read_shift_history
from desk.inbox import get_inbox
from desk.receive import initialize_receipts, receive_bundle
from draft.create import create_draft, initialize_drafts
from draft.read import load_head_revision, read_draft
from draft.revisions import RevisionConflict, initialize_revisions, save_revision
from handoff.archive import get_bundle, initialize_archive
from handoff.issue import HandoffBlocked, issue_bundle
from recording.listen import listen
from recording.register import RecordingExists, initialize_recordings, register_recording
from recording.seed import seed_recordings
from review.placement import project_note
from review.queue import list_pending_notes, list_revision_notes
from review.resolve import ResolutionConflict, resolve_note
from review.submit import get_note, initialize_annotations, submit_note


SAMPLES = Path(__file__).resolve().parent.parent / 'samples'
DEFAULT_SEED = SAMPLES / 'seed.json'
MAX_BODY_BYTES = 1024 * 1024


@contextmanager
def _transaction(db_path, *, write):
    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        with db:
            yield db


def initialize_service(db_path, seed_path=DEFAULT_SEED):
    seed_path = Path(seed_path)
    seed = json.loads(seed_path.read_text(encoding='utf-8'))
    recordings = json.loads((seed_path.parent / seed['recording_manifest']).read_text(encoding='utf-8'))
    with _transaction(db_path, write=True) as db:
        initialize_recordings(db)
        initialize_drafts(db)
        initialize_revisions(db)
        initialize_annotations(db)
        initialize_archive(db)
        initialize_citations(db)
        initialize_policy(db, seed.get('stale_issue_policy'))
        initialize_shifts(db)
        initialize_receipts(db)
        return {
            'recordings_added': seed_recordings(db, recordings),
            'shifts_added': seed_shifts(db, seed['shifts']),
        }


def _fields(data, required, optional=()):
    required = set(required)
    missing = required - data.keys()
    unexpected = data.keys() - (required | set(optional))
    if missing or unexpected:
        raise ValueError(f'请求字段不匹配，缺少 {sorted(missing)}，多出 {sorted(unexpected)}')


def _shift_action(db, data):
    _fields(data, ('shift_id', 'action'), ('recording_id', 'bundle_id'))
    match data['action']:
        case 'claim':
            _fields(data, ('shift_id', 'action', 'recording_id'))
            return claim_intake(db, data['shift_id'], data['recording_id'])
        case 'receive':
            _fields(data, ('shift_id', 'action', 'bundle_id'))
            return receive_bundle(db, data['shift_id'], data['bundle_id'])
        case _:
            raise ValueError('未知班次动作')


def _write_request(db, path, data):
    match path:
        case '/recordings':
            _fields(data, ('recording_id', 'duration_ms', 'source', 'windows'))
            return 201, register_recording(db, **data)
        case '/drafts':
            _fields(data, ('recording_id', 'segments'))
            return 201, create_draft(db, **data)
        case '/save':
            _fields(data, ('draft_id', 'base_revision', 'edits'))
            return 201, save_revision(db, **data)
        case '/note':
            _fields(data, ('draft_id', 'base_revision', 'segment_id', 'start', 'end', 'comment'), ('required',))
            return 201, submit_note(db, **data)
        case '/resolve':
            _fields(data, ('note_id', 'result'))
            return 200, resolve_note(db, **data)
        case '/issue':
            _fields(data, ('draft_id', 'revision'), ('citation_id', 'citation_epoch'))
            return 201, issue_bundle(db, **data)
        case '/citations':
            _fields(data, ('draft_id', 'base_revision', 'occurrence_ids'))
            return 201, register_citation(db, **data)
        case '/citation-splits':
            _fields(data, ('citation_id',))
            return 200, split_citation(db, **data)
        case '/shift':
            return 200, _shift_action(db, data)
        case _:
            raise KeyError('HTTP 路由不存在')


def _read_request(db, path, data):
    match path:
        case '/listen':
            _fields(data, ('recording_id',), ('window', 'start_ms', 'end_ms'))
            return listen(db, data['recording_id'], {key: value for key, value in data.items() if key != 'recording_id'})
        case '/draft':
            _fields(data, ('draft_id',), ('revision',))
            return read_draft(db, data['draft_id'], data.get('revision'), list_revision_notes)
        case '/note':
            _fields(data, ('note_id',))
            note = get_note(db, data['note_id'])
            return project_note(note, load_head_revision(db, note['draft_id']))
        case '/pending':
            _fields(data, ('draft_id',))
            head = load_head_revision(db, data['draft_id'])
            return {'draft_id': head.draft_id, 'notes': list_pending_notes(db, head.draft_id)}
        case '/receipt':
            _fields(data, ('bundle_id',))
            return get_bundle(db, data['bundle_id'])
        case '/citations':
            _fields(data, (), ('citation_id', 'short_code'))
            return read_citation(db, data.get('citation_id'), data.get('short_code'))
        case '/shift':
            _fields(data, ('shift_id',), ('view',))
            match data.get('view', 'inbox'):
                case 'inbox':
                    return get_inbox(db, data['shift_id'])
                case 'history':
                    return read_shift_history(db, data['shift_id'])
                case _:
                    raise ValueError('未知班次视图')
        case _:
            raise KeyError('HTTP 路由不存在')


def dispatch_request(db, method, path, data):
    if not isinstance(data, dict):
        raise ValueError('请求内容须为对象')
    if method == 'GET':
        return 200, _read_request(db, path, data)
    if method == 'POST':
        return _write_request(db, path, data)
    raise ValueError('请求方法须为 GET 或 POST')


def _query_fields(query):
    data = {}
    integer_fields = {'draft_id', 'revision', 'note_id', 'bundle_id', 'citation_id', 'start_ms', 'end_ms'}
    for name, values in parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=16).items():
        if len(values) != 1:
            raise ValueError(f'查询字段 {name} 只能出现一次')
        value = values[0]
        if name in integer_fields:
            digits = value.removeprefix('-')
            if not digits or not digits.isascii() or not digits.isdecimal():
                raise ValueError(f'{name} 须为十进制整数')
            value = int(value)
        data[name] = value
    return data


class DeskRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._handle('GET')

    def do_POST(self):
        self._handle('POST')

    def _body(self):
        if self.headers.get_content_type() != 'application/json':
            raise ValueError('POST 须使用 application/json')
        length = int(self.headers.get('Content-Length', '0'))
        if not 0 < length <= MAX_BODY_BYTES:
            raise ValueError('请求体大小须介于 1 字节和 1 MiB 之间')
        return json.loads(self.rfile.read(length).decode('utf-8'))

    def _send_json(self, status, body):
        encoded = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _error(self, status, code, message, **details):
        self._send_json(status, {'error': {'code': code, 'message': message, **details}})

    def _handle(self, method):
        try:
            url = urlsplit(self.path)
            if method == 'GET':
                data = _query_fields(url.query)
            else:
                if url.query:
                    raise ValueError('POST 请求参数须置于 JSON 请求体')
                data = self._body()
            with _transaction(self.server.db_path, write=method == 'POST') as db:
                status, body = dispatch_request(db, method, url.path, data)
        except HandoffBlocked as error:
            self._error(409, 'required_notes_pending', str(error), note_ids=error.note_ids)
        except CitationConflict as error:
            self._error(409, error.code, str(error), **error.details)
        except RevisionConflict as error:
            self._error(409, 'stale_revision', str(error), current_revision=error.current_revision)
        except ResolutionConflict as error:
            self._error(409, 'resolution_conflict', str(error))
        except RecordingExists as error:
            self._error(409, 'recording_exists', str(error))
        except KeyError as error:
            self._error(404, 'not_found', str(error.args[0]))
        except (ValueError, RecursionError) as error:
            self._error(400, 'invalid_request', str(error))
        except sqlite3.Error as error:
            self.log_error('SQLite request failed: %s', error)
            self._error(500, 'storage_error', '无法完成本次存储操作')
        else:
            self._send_json(status, body)


class DeskServer(ThreadingHTTPServer):
    def __init__(self, db_path, port):
        self.db_path = db_path
        super().__init__(('127.0.0.1', port), DeskRequestHandler)

    @property
    def origin(self):
        return f'http://127.0.0.1:{self.server_address[1]}'


@contextmanager
def running_service(db_path, seed_path=DEFAULT_SEED):
    initialize_service(db_path, seed_path)
    with DeskServer(db_path, 0) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        try:
            yield server.origin
        finally:
            server.shutdown()
            thread.join()


def _demo_request(origin, step):
    payload = None
    headers = {}
    if 'body' in step:
        payload = json.dumps(step['body'], ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    request = Request(origin + step['path'], data=payload, headers=headers, method=step['method'])
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        actual = json.load(response)
        if response.code != step['status']:
            raise RuntimeError(f'{step["name"]}: HTTP {response.code} {actual!r}')
    return actual


def _demo_placements(note):
    return [
        [part['segment_id'], part['start'], part['end'], *[word['text'] for word in part['words']]]
        for part in note['placements']
    ]


def _run_demo():
    steps = json.loads((SAMPLES / 'requests.json').read_text(encoding='utf-8'))
    results = {}
    with TemporaryDirectory(prefix='oral-history-') as folder:
        with running_service(Path(folder) / 'desk.sqlite3') as origin:
            for step in steps:
                result = _demo_request(origin, step)
                results[step['name']] = result
                print(json.dumps({'step': step['name'], 'result': result}, ensure_ascii=False))
    current = results['live']['notes'][0]
    issued = results['issue']
    frozen = issued['manuscript']['notes'][0]
    expected = [['S1', 0, 1, '桥'], ['S2', 1, 2, '灯']]
    actual = _demo_placements(current)
    downstream_actual = _demo_placements(frozen)
    if actual != expected or downstream_actual != expected:
        raise RuntimeError('校读或交审片段与样例手算位置不符')
    if current['note_id'] != frozen['note_id'] or current != results['note']:
        raise RuntimeError('校读批注号或提交视图不一致')
    if results['blocked']['error'].get('note_ids') != [current['note_id']]:
        raise RuntimeError('欠项与实际批注号不一致')
    if results['receipt'] != issued or results['receive']['bundle_id'] != issued['bundle_id']:
        raise RuntimeError('签收或复领没有对应原交审件')
    if results['done']['tasks'] or results['listen']['end_ms'] != 3000:
        raise RuntimeError('待办或原声末段和样例不一致')
    evidence = {
        'case_id': 'V6',
        'input': [step['body'] for step in steps if step['name'] in ('draft', 'edit', 'note')],
        'expected': expected,
        'actual': actual,
        'downstream_expected': expected,
        'downstream_actual': downstream_actual,
        'code_paths': ['draft/edit.py', 'draft/revisions.py', 'review/placement.py', 'handoff/assemble.py'],
        'oracle': '手工点数两个存续原词在编辑后稿次的段号及左右词位',
    }
    print('POINTWISE_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))
    _run_citation_demo()


def _run_citation_demo():
    steps = json.loads((SAMPLES / 'citation-demo.json').read_text(encoding='utf-8'))
    results = {}
    with TemporaryDirectory(prefix='oral-citation-demo-') as folder:
        with running_service(Path(folder) / 'desk.sqlite3') as origin:
            for step in steps:
                result = _demo_request(origin, step)
                results[step['name']] = result
                print(json.dumps({'step': step['name'], 'result': result}, ensure_ascii=False))
    registered = results['register']
    shared = registered['short_code']
    split = results['split']
    first = results['first']
    relabel = results['relabel']
    [signed] = first['manuscript']['citations']
    if (signed['occurrence_id'], signed['short_code'], signed['source']['start_ms'],
            signed['source']['end_ms']) != ('1:1', shared, 0, 4):
        raise RuntimeError('首稿带号校样应只含 0–4 毫秒的桥及共用号')
    if split['old_code_status'] != 'retained':
        raise RuntimeError('只签过一处的旧号应留给该处')
    if results['current'] != split:
        raise RuntimeError('拆分后的现用号应与裁定一致')
    retained, relabeled = split['citations']
    if retained['short_code'] != shared or relabeled['short_code'] == shared:
        raise RuntimeError('拆分后应有一处沿用旧号、另一处换新号')
    [change] = relabel['manuscript']['citation_changes']
    if (change['occurrence_id'], change['old_short_code'], change['new_short_code']) != (
            relabeled['occurrence_id'], shared, relabeled['short_code']):
        raise RuntimeError('换号清单与裁定不一致')
    if [label['short_code'] for label in relabel['manuscript']['citations']] != [
            label['short_code'] for label in split['citations']]:
        raise RuntimeError('换号签发应采用现用号')
    if results['receipt'] != first or results['receive']['bundle_id'] != first['bundle_id']:
        raise RuntimeError('复领或签收没有对应首稿交审件')
    evidence = {
        'case_id': 'V9',
        'input': [step['body'] for step in steps if step['name'] in ('register', 'split')],
        'expected': {'shared_code': shared, 'retained': retained['occurrence_id'],
                     'relabeled': relabeled['occurrence_id']},
        'actual': {'old_code_status': split['old_code_status'],
                   'citations': split['citations'], 'citation_changes': relabel['manuscript']['citation_changes']},
        'code_paths': ['citations/service.py', 'handoff/issue.py', 'handoff/archive.py'],
        'oracle': '两处同字共用一号，只签过一处时拆分留旧号、另一处领新号，换号签发按现用号并列出实际换号',
    }
    print('CITATION_SCENARIO ' + json.dumps(evidence, ensure_ascii=False))


def main(argv=None):
    parser = argparse.ArgumentParser(description='口述史馆听写与交审服务')
    actions = parser.add_subparsers(dest='command', required=True)
    for command in ('init', 'serve'):
        action = actions.add_parser(command)
        action.add_argument('--db', type=Path, default=Path('desk.sqlite3'))
        action.add_argument('--seed', type=Path, default=DEFAULT_SEED)
        if command == 'serve':
            action.add_argument('--port', type=int, default=8765)
    actions.add_parser('demo')
    args = parser.parse_args(argv)
    if args.command == 'demo':
        _run_demo()
        return
    added = initialize_service(args.db, args.seed)
    if args.command == 'init':
        print(json.dumps(added, ensure_ascii=False))
        return
    with DeskServer(args.db, args.port) as server:
        print(server.origin, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
