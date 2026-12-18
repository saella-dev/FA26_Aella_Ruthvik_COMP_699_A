import io
import base64
import os
from PIL import Image, ImageOps
from flask import Blueprint, request, render_template, abort, current_app, send_file, redirect, url_for
from .database import get_db

workspace_bp = Blueprint('workspace', __name__)


def compose(first, second, x, y, angle):
    layers = []
    for path in (first, second):
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert('RGBA')
            image.thumbnail((900, 900))
            layers.append(image)
    a, b = layers
    b = b.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
    left, top = min(0, x), min(0, y)
    canvas = Image.new('RGBA', (max(a.width, x+b.width)-left, max(a.height, y+b.height)-top))
    canvas.alpha_composite(a, (-left, -top))
    canvas.alpha_composite(b, (x-left, y-top))
    output = io.BytesIO()
    canvas.save(output, format='PNG')
    return output.getvalue()


@workspace_bp.route('/reconstruct/<int:source>/<int:candidate>', methods=['GET', 'POST'])
def reconstruct(source, candidate):
    db = get_db()
    a, b = [db.execute('SELECT * FROM manuscript_fragments WHERE id=?', (i,)).fetchone() for i in (source, candidate)]
    if not a or not b or source == candidate:
        abort(404)
    preview = None
    values = {'x': 400, 'y': 0, 'angle': 0, 'notes': ''}
    if request.method == 'POST':
        try:
            x, y, angle = [int(request.form[k]) for k in ('x', 'y', 'angle')]
            if abs(x)>1800 or abs(y)>1800 or abs(angle)>180:
                raise ValueError
            png = compose(*(os.path.join(current_app.config['UPLOAD_FOLDER'], r['image_filename']) for r in (a,b)), x,y,angle)
        except (ValueError, KeyError, OSError):
            abort(400)
        values = dict(x=x, y=y, angle=angle, notes=request.form.get('notes','')[:2000])
        if request.form.get('action') == 'preview':
            preview = base64.b64encode(png).decode('ascii')
        else:
            cur = db.execute('INSERT INTO reconstructions(source_id,candidate_id,x,y,angle,notes,png) VALUES(?,?,?,?,?,?,?)', (source,candidate,x,y,angle,values['notes'],png))
            db.commit()
            return redirect(url_for('workspace.saved', record_id=cur.lastrowid))
    records = db.execute('SELECT id,notes,created_at FROM reconstructions WHERE source_id=? AND candidate_id=? ORDER BY id DESC',(source,candidate)).fetchall()
    return render_template('fragments/reconstruction.html', a=a,b=b,records=records, preview=preview, values=values)


@workspace_bp.get('/reconstructions/<int:record_id>')
def saved(record_id):
    row = get_db().execute('SELECT png FROM reconstructions WHERE id=?',(record_id,)).fetchone()
    if not row:
        abort(404)
    return send_file(io.BytesIO(row['png']), mimetype='image/png', download_name=f'reconstruction-{record_id}.png', as_attachment=True)
