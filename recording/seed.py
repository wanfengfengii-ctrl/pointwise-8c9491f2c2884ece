from recording.register import get_recording, register_recording


def seed_recordings(db, entries):
    if not isinstance(entries, list):
        raise ValueError('样例录音清单须为数组')
    added = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError('样例录音须为对象')
        recording_id = entry.get('recording_id')
        try:
            get_recording(db, recording_id)
        except KeyError:
            if set(entry) != {'recording_id', 'duration_ms', 'source', 'windows'}:
                raise ValueError('缺失样例录音须提供完整登记字段')
            register_recording(db, **entry)
            added.append(recording_id)
    return added
