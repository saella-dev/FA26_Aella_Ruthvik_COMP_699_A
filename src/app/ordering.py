from flask import Blueprint, render_template, request, abort
from .database import get_db
from .sequences import rank_sequences

ordering_bp = Blueprint('ordering', __name__)


def sequence_valid(records):
    pages = {}
    for row in records:
        reference = (row['manuscript_reference'] or '').strip().casefold()
        page = (row['page_number'] or '').strip()
        if reference and page.isdecimal():
            key = ((row['collection_name'] or '').strip().casefold(), reference)
            number = int(page)
            if key in pages and number < pages[key]:
                return False
            pages[key] = number
    return True


@ordering_bp.route('/ordering', methods=['GET', 'POST'])
def ordering():
    db = get_db()
    rows = db.execute('SELECT * FROM manuscript_fragments ORDER BY id').fetchall()
    lookup = {r['id']: r for r in rows}
    edges = db.execute('SELECT m.*, a.fragment_identifier AS source, b.fragment_identifier AS candidate FROM fragment_matches m JOIN manuscript_fragments a ON a.id=m.source_fragment_id JOIN manuscript_fragments b ON b.id=m.candidate_fragment_id ORDER BY score DESC').fetchall()
    result = None
    alternatives = None
    error = None
    proposed = truth = ''
    if request.method == 'POST':
        proposed = request.form.get('proposed', '')
        truth = request.form.get('truth', '')
        try:
            ids = [int(v.strip()) for v in proposed.split(',')]
            known = [int(v.strip()) for v in truth.split(',')] if truth.strip() else []
            if len(ids) < 2 or len(set(ids)) != len(ids) or not set(ids).issubset(lookup):
                raise ValueError
            if known and (len(known) != len(ids) or set(known) != set(ids)):
                raise ValueError
        except ValueError:
            return render_template("fragments/ordering.html", rows=rows, edges=edges, error="Enter distinct existing record IDs and a known order containing the same IDs.", proposed=proposed, truth=truth), 400
        if request.form.get("action") == "generate":
            try:
                alternatives = rank_sequences(ids, {(e["source_fragment_id"],e["candidate_fragment_id"]):e["score"] for e in edges if e["review_status"] != "rejected"}, lambda order: sequence_valid([lookup[i] for i in order]))
            except ValueError as exc:
                error = str(exc)
        valid = sequence_valid([lookup[i] for i in ids])
        result = dict(valid=valid, exact=(ids == known) if known else None,
                      accuracy=sum(a == b for a,b in zip(ids,known))/len(ids) if known else None)
    return render_template('fragments/ordering.html', rows=rows, edges=edges, result=result, proposed=proposed, truth=truth, alternatives=alternatives, error=error)
