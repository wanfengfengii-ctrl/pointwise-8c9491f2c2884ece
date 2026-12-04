from draft.read import render_revision
from review.queue import list_revision_notes


def assemble_bundle(db, revision):
    manuscript = render_revision(revision)
    manuscript['notes'] = list_revision_notes(db, revision)
    return manuscript
