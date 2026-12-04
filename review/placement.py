from itertools import groupby

from draft.occurrences import index_occurrences


def group_fragments(segments, selected_positions):
    fragments = []
    for segment in segments:
        segment_id = segment['segment_id']
        groups = groupby(
            enumerate(segment['words']),
            key=lambda placed: (segment_id, placed[0]) in selected_positions,
        )
        for selected, run in groups:
            if selected:
                adjacent = list(run)
                fragments.append({
                    'segment_id': segment_id,
                    'start': adjacent[0][0],
                    'end': adjacent[-1][0] + 1,
                    'words': [word for _, word in adjacent],
                })
    return fragments


def project_note(note, revision):
    index = index_occurrences(revision.segments)
    selected = {word['occurrence_id'] for word in note['original']['words']}
    placements = group_fragments(revision.segments, {index[identity] for identity in selected & index.keys()})
    return {
        **note,
        'target_revision': revision.revision,
        'placement_status': 'placed' if placements else 'unplaced',
        'placements': placements,
    }
