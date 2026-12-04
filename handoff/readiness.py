from review.queue import list_pending_notes


def find_blocking_notes(db, draft_id):
    return [note['note_id'] for note in list_pending_notes(db, draft_id) if note['required']]
