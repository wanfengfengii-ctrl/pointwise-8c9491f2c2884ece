from dataclasses import dataclass

from recording.register import get_recording
from recording.windows import validate_window


@dataclass(frozen=True)
class SourceReference:
    recording_id: str
    source: str
    start_ms: int
    end_ms: int
    window: str | None


def resolve_source(db, recording_id, selector):
    recording = get_recording(db, recording_id)
    if not isinstance(selector, dict):
        raise ValueError('原声出处须为对象')
    if selector.get('recording_id', recording_id) != recording_id:
        raise ValueError('原声出处不属于该稿件的录音')
    fields = set(selector) - {'recording_id'}
    if fields == {'window'}:
        name = selector['window']
        if not isinstance(name, str) or name not in recording['windows']:
            raise ValueError('录音中没有所请求的具名段')
        bounds = recording['windows'][name]
    elif fields == {'start_ms', 'end_ms'}:
        name = None
        bounds = selector
    else:
        raise ValueError('须指定具名段或一对毫秒边界')
    span = validate_window(recording['duration_ms'], bounds['start_ms'], bounds['end_ms'])
    return SourceReference(recording_id, recording['source'], span.start_ms, span.end_ms, name)
