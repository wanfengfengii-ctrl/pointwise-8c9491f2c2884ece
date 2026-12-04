from copy import deepcopy
from dataclasses import asdict
from itertools import count

from draft.occurrences import new_occurrence


def _segment(segments, segment_id):
    if not isinstance(segment_id, str) or segment_id not in segments:
        raise ValueError('编辑所指段落不存在')
    return segments[segment_id]


def _span(words, edit):
    start, end = edit.get('start'), edit.get('end')
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(words):
        raise ValueError('编辑源区间须为非空的段内词区间')
    return start, end


def _insertion_offset(words, edit):
    offset = edit.get('at')
    if type(offset) is not int or not 0 <= offset <= len(words):
        raise ValueError('插入位置越界')
    return offset


def _move(segments, source_words, edit):
    start, end = _span(source_words, edit)
    target_words = _segment(segments, edit.get('to_segment_id'))['words']
    moving = source_words[start:end]
    del source_words[start:end]
    offset = _insertion_offset(target_words, edit)
    target_words[offset:offset] = moving


def _record(segment, edit, revision, ordinals):
    words = segment['words']
    offset = _insertion_offset(words, edit)
    incoming = edit.get('words')
    if not isinstance(incoming, list) or not incoming:
        raise ValueError('重录须提供非空词数组')
    additions = [
        asdict(new_occurrence(revision, next(ordinals), text, segment['source']))
        for text in incoming
    ]
    words[offset:offset] = additions


def apply_edits(original_segments, edits, revision):
    if not isinstance(edits, list) or not edits:
        raise ValueError('保存须提供非空编辑数组')
    candidate = deepcopy(original_segments)
    segments = {segment['segment_id']: segment for segment in candidate}
    ordinals = count(1)
    for edit in edits:
        if not isinstance(edit, dict):
            raise ValueError('编辑项须为对象')
        segment = _segment(segments, edit.get('segment_id'))
        words = segment['words']
        match edit.get('op'):
            case 'move':
                _move(segments, words, edit)
            case 'delete':
                start, end = _span(words, edit)
                del words[start:end]
            case 'record':
                _record(segment, edit, revision, ordinals)
            case _:
                raise ValueError('未知编辑动作')
    return candidate
