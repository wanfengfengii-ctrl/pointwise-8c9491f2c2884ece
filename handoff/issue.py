from draft.read import load_revision
from handoff.archive import store_bundle
from handoff.assemble import assemble_bundle
from handoff.readiness import find_blocking_notes


class HandoffBlocked(Exception):
    def __init__(self, note_ids):
        super().__init__('稿件还有待核的必核意见')
        self.note_ids = note_ids


def issue_bundle(db, draft_id, revision):
    target = load_revision(db, draft_id, revision)
    blockers = find_blocking_notes(db, draft_id)
    if blockers:
        raise HandoffBlocked(blockers)
    manuscript = assemble_bundle(db, target)
    return store_bundle(db, manuscript)
