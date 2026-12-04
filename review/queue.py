from review.placement import project_note
from review.submit import list_notes


def list_pending_notes(db, draft_id):
    return [note for note in list_notes(db, draft_id) if note['status'] == 'pending']


def list_revision_notes(db, revision):
    return [
        project_note(note, revision)
        for note in list_notes(db, revision.draft_id)
        if note['original']['revision'] <= revision.revision
    ]
