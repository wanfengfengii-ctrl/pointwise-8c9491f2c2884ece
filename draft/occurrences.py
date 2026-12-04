from dataclasses import dataclass


@dataclass(frozen=True)
class Occurrence:
    occurrence_id: str
    text: str
    source: dict


def new_occurrence(revision, ordinal, text, source):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('词须为非空字符串')
    return Occurrence(f'{revision}:{ordinal}', text, source)


def index_occurrences(segments):
    positions = {}
    for segment in segments:
        for offset, occurrence in enumerate(segment['words']):
            identity = occurrence['occurrence_id']
            if identity in positions:
                raise ValueError('同一词出现不能在一个稿次占据两个位置')
            positions[identity] = (segment['segment_id'], offset)
    return positions


def validate_unique_occurrences(segments):
    index_occurrences(segments)
