from draft.read import load_revision


def resolve_original_selection(db, draft_id, base_revision, segment_id, start, end):
    revision = load_revision(db, draft_id, base_revision)
    if not isinstance(segment_id, str) or not segment_id.strip():
        raise ValueError('选区须指明原段')
    for segment in revision.segments:
        if segment['segment_id'] == segment_id:
            words = segment['words']
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(words):
                raise ValueError('选区须为原稿中完整且非空的段内词区间')
            return {
                'revision': revision.revision,
                'segment_id': segment_id,
                'start': start,
                'end': end,
                'source': segment['source'],
                'words': words[start:end],
            }
    raise ValueError('原稿次中没有所选段')
