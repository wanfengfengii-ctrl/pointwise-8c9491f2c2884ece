from review.submit import get_note


class ResolutionConflict(Exception):
    pass


def resolve_note(db, note_id, result):
    if result not in ('confirmed', 'corrected'):
        raise ValueError('复核结果须为 confirmed 或 corrected')
    note = get_note(db, note_id)
    if note['result'] == result:
        return note
    if note['status'] == 'resolved':
        raise ResolutionConflict('批注已用其他结果办结')
    db.execute('UPDATE notes SET result = ? WHERE note_id = ?', (result, note_id))
    return get_note(db, note_id)
