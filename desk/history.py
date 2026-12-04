from desk.assign import get_shift, list_claims
from desk.receive import list_receipts
from handoff.archive import get_bundle


def read_shift_history(db, shift_id):
    shift = get_shift(db, shift_id)
    receipts = []
    for receipt in list_receipts(db, shift_id):
        bundle = get_bundle(db, receipt['bundle_id'])
        receipts.append({
            **receipt,
            'draft_id': bundle['draft_id'],
            'revision': bundle['revision'],
            'first_issue_id': bundle['first_issue_id'],
        })
    return {'shift': shift, 'claims': list_claims(db, shift_id), 'receipts': receipts}
