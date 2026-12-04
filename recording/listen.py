from dataclasses import asdict

from recording.source import resolve_source


def listen(db, recording_id, selector):
    reference = resolve_source(db, recording_id, selector)
    return asdict(reference)
