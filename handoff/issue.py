from citations.service import apply_citation_issue, record_citation_uses, validate_citation_request
from draft.read import load_revision
from handoff.archive import store_bundle
from handoff.assemble import assemble_bundle
from handoff.readiness import find_blocking_notes


class HandoffBlocked(Exception):
    def __init__(self, note_ids):
        super().__init__('稿件还有待核的必核意见')
        self.note_ids = note_ids


def issue_bundle(db, draft_id, revision, citation_id=None, citation_epoch=None):
    target = load_revision(db, draft_id, revision)
    if citation_id is None and citation_epoch is not None:
        raise ValueError('带号签发须同时给出引文组号与代次')
    if citation_id is None:
        blockers = find_blocking_notes(db, draft_id)
        if blockers:
            raise HandoffBlocked(blockers)
        manuscript = assemble_bundle(db, target)
        return store_bundle(db, manuscript)
    validate_citation_request(db, target, citation_id, citation_epoch)
    blockers = find_blocking_notes(db, draft_id)
    if blockers:
        raise HandoffBlocked(blockers)
    issued_citation, labels, changes, uses = apply_citation_issue(
        db, target, citation_id, citation_epoch
    )
    manuscript = assemble_bundle(db, target)
    manuscript['citation_id'] = issued_citation
    manuscript['citations'] = labels
    if changes:
        manuscript['citation_changes'] = changes
    bundle = store_bundle(db, manuscript)
    record_citation_uses(db, issued_citation, bundle['bundle_id'], uses)
    return bundle
