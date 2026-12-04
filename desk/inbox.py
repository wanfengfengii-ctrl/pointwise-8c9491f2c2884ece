from desk.assign import get_shift, list_claims
from draft.read import list_heads_for_recording, load_revision
from handoff.archive import list_issued_revisions
from review.queue import list_pending_notes


def _draft_tasks(db, claim, head):
    draft_id, revision = head['draft_id'], head['revision']
    task = {
        'claim_id': claim['claim_id'],
        'recording_id': claim['recording_id'],
        'draft_id': draft_id,
        'revision': revision,
    }
    if revision not in list_issued_revisions(db, draft_id):
        layout = load_revision(db, draft_id, revision).segments
        yield {
            **task,
            'kind': 'review_draft',
            'segments': [{'segment_id': segment['segment_id'], 'source': segment['source']} for segment in layout],
        }
    for note in list_pending_notes(db, draft_id):
        yield {**task, 'kind': 'review_note', 'note_id': note['note_id'], 'required': note['required']}


def get_inbox(db, shift_id):
    shift = get_shift(db, shift_id)
    tasks = []
    for claim in list_claims(db, shift_id):
        heads = list_heads_for_recording(db, claim['recording_id'])
        if not heads:
            tasks.append({
                'kind': 'transcribe',
                'claim_id': claim['claim_id'],
                'recording_id': claim['recording_id'],
            })
        for head in heads:
            tasks.extend(_draft_tasks(db, claim, head))
    return {'shift': shift, 'tasks': tasks}
