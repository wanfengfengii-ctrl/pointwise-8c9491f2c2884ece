import json
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from desk.http import DEFAULT_SEED, running_service


class DeskCase(unittest.TestCase):
    def setUp(self):
        self.workspace = Path(self.enterContext(TemporaryDirectory(prefix='oral-archive-test-')))
        self.db_path = self.workspace / 'desk.sqlite3'
        self.services = self.enterContext(ExitStack())
        self.restart()

    def restart(self, seed=DEFAULT_SEED):
        self.services.close()
        self.origin = self.services.enter_context(running_service(self.db_path, seed))

    def request(self, method, path, expected, body=None):
        headers = {}
        payload = None
        if body is not None:
            headers['Content-Type'] = 'application/json'
            payload = json.dumps(body, ensure_ascii=False).encode('utf-8')
        request = Request(self.origin + path, data=payload, headers=headers, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            value = json.load(response)
            self.assertEqual(response.code, expected, value)
        return value

    def get(self, path, expected=200, **query):
        if query:
            path += '?' + urlencode(query)
        return self.request('GET', path, expected)

    def post(self, path, expected=200, **body):
        return self.request('POST', path, expected, body)

    def create(self, segments=None, recording_id='river'):
        if segments is None:
            segments = [
                {'segment_id': 'S1', 'source': {'window': '开场'}, 'words': ['桥', '灯', '石']},
                {'segment_id': 'S2', 'source': {'window': '后段'}, 'words': ['桥', '岸']},
                {'segment_id': 'S3', 'source': {'window': '开场'}, 'words': ['尾']},
            ]
        return self.post('/drafts', 201, recording_id=recording_id, segments=segments)

    def read(self, draft_id=1, revision=None):
        query = {} if revision is None else {'revision': revision}
        return self.get('/draft', draft_id=draft_id, **query)

    def save(self, base_revision, *edits, draft_id=1, expected=201):
        return self.post('/save', expected, draft_id=draft_id, base_revision=base_revision, edits=list(edits))

    def note(self, start, end, *, draft_id=1, base_revision=1, segment_id='S1', required=True, expected=201):
        return self.post('/note', expected, draft_id=draft_id, base_revision=base_revision,
                         segment_id=segment_id, start=start, end=end, required=required, comment='回听确认原词')

    def resolve(self, note_id, result='confirmed', expected=200):
        return self.post('/resolve', expected, note_id=note_id, result=result)

    def issue(self, revision, *, draft_id=1, expected=201):
        return self.post('/issue', expected, draft_id=draft_id, revision=revision)

    def claim(self, shift_id='day', recording_id='river', expected=200):
        return self.post('/shift', expected, shift_id=shift_id, action='claim', recording_id=recording_id)

    def receive(self, bundle_id, shift_id='evening', expected=200):
        return self.post('/shift', expected, shift_id=shift_id, action='receive', bundle_id=bundle_id)

    def inbox(self, shift_id='day'):
        return self.get('/shift', shift_id=shift_id)['tasks']


def locations(note):
    return [(part['segment_id'], part['start'], part['end']) for part in note['placements']]


def texts(draft):
    return [[word['text'] for word in segment['words']] for segment in draft['segments']]


def move(segment_id, start, end, to_segment_id, at):
    return {'op': 'move', 'segment_id': segment_id, 'start': start, 'end': end,
            'to_segment_id': to_segment_id, 'at': at}


def delete(segment_id, start, end):
    return {'op': 'delete', 'segment_id': segment_id, 'start': start, 'end': end}


def record(segment_id, at, *words):
    return {'op': 'record', 'segment_id': segment_id, 'at': at, 'words': list(words)}
