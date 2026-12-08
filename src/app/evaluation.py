from flask import Blueprint, render_template, request, abort
from .database import get_db

evaluation_bp = Blueprint('evaluation', __name__)


def top_k(rankings, truth, k):
    if not truth:
        return None
    return sum(bool(set(rankings.get(source, [])[:k]) & set(targets)) for source, targets in truth.items()) / len(truth)


@evaluation_bp.route('/evaluation', methods=['GET','POST'])
def evaluate():
    db = get_db()
    if request.method == 'POST':
        source = request.form.get('source', type=int)
        candidate = request.form.get('candidate', type=int)
        ids = {r[0] for r in db.execute('SELECT id FROM manuscript_fragments')}
        if source not in ids or candidate not in ids or source == candidate:
            abort(400)
        db.execute('INSERT OR IGNORE INTO known_pairs VALUES (?,?)',(source,candidate))
        db.commit()
    truth, rankings = {}, {}
    for s,c in db.execute('SELECT source_id,candidate_id FROM known_pairs'):
        truth.setdefault(s,[]).append(c)
    for s,c in db.execute('SELECT source_fragment_id,candidate_fragment_id FROM fragment_matches ORDER BY score DESC,candidate_fragment_id'):
        rankings.setdefault(s,[]).append(c)
    return render_template('fragments/evaluation.html', fragments=db.execute('SELECT id,title,fragment_identifier FROM manuscript_fragments ORDER BY title').fetchall(), count=len(truth), metrics={k:top_k(rankings,truth,k) for k in (1,3,5)})
