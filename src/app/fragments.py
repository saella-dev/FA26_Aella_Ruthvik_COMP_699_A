"""Fragment catalogue, comparison, review, and export routes."""
import csv
import io
import math
import os
import uuid
from werkzeug.utils import secure_filename
from flask import (Blueprint, current_app, flash, redirect, render_template, request,
                   url_for, send_from_directory, abort, Response, jsonify)
from PIL import Image, UnidentifiedImageError
from .database import get_db
from .matching import similarity, text_similarity, combined_similarity, metadata_evidence, weighted_score

fragments_bp = Blueprint("fragments", __name__)
CATEGORIES = ("complete", "paired", "orphan")

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_EXTENSIONS"]

def _fragment_or_404(fid):
    row = get_db().execute("SELECT * FROM manuscript_fragments WHERE id=?", (fid,)).fetchone()
    if row is None: abort(404)
    return row

def _form_values():
    keys = ["title", "fragment_identifier", "description", "page_number", "manuscript_reference",
            "transcription", "fragment_type", "collection_name"]
    return {k: request.form.get(k, "orphan" if k == "fragment_type" else "").strip() for k in keys}

def _validate(form, image=None, required_image=False, current_id=None):
    if not form["title"] or not form["fragment_identifier"]:
        return "Title and fragment identifier are required."
    if len(form["title"]) > 200 or len(form["fragment_identifier"]) > 100:
        return "Title or identifier exceeds the allowed length."
    if form["fragment_type"] not in CATEGORIES:
        return "Select a valid fragment category."
    duplicate = get_db().execute("SELECT id FROM manuscript_fragments WHERE fragment_identifier=? AND id<>COALESCE(?, -1)",
                                 (form["fragment_identifier"], current_id)).fetchone()
    if duplicate: return "A fragment with this identifier already exists."
    if required_image and (image is None or not image.filename): return "Please select a manuscript image."
    if image and image.filename:
        if not allowed_file(image.filename): return "Unsupported image format. Use PNG, JPG, JPEG, TIF, TIFF, or WEBP."
        try:
            image.stream.seek(0)
            with Image.open(image.stream) as im: im.verify()
            image.stream.seek(0)
        except (UnidentifiedImageError, OSError, ValueError):
            return "The uploaded file is not a valid readable image."
    return None

def _save_image(image):
    filename = f"{uuid.uuid4().hex}_{secure_filename(image.filename)}"
    image.save(os.path.join(current_app.config["UPLOAD_FOLDER"], filename))
    return filename

def _csv_safe(value):
    """Prevent spreadsheet formula execution in exported text fields."""
    if value is None: return ""
    value = str(value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value

@fragments_bp.route("/")
def index():
    q = request.args.get("q", "").strip()[:150]
    kind = request.args.get("type", "").strip()
    collection = request.args.get("collection", "").strip()[:150]
    sort = request.args.get("sort", "newest")
    page = max(1, request.args.get("page", 1, type=int) or 1)
    per_page = current_app.config.get("PAGE_SIZE", 12)
    order = {"newest": "created_at DESC, id DESC", "oldest": "created_at ASC, id ASC",
             "title": "title COLLATE NOCASE ASC", "identifier": "fragment_identifier COLLATE NOCASE ASC"}.get(sort, "created_at DESC, id DESC")
    where, args = ["1=1"], []
    if q:
        p = f"%{q}%"
        where.append("(title LIKE ? OR fragment_identifier LIKE ? OR page_number LIKE ? OR collection_name LIKE ? OR manuscript_reference LIKE ? OR description LIKE ? OR transcription LIKE ?)")
        args.extend([p] * 7)
    if kind in CATEGORIES: where.append("fragment_type=?"); args.append(kind)
    if collection: where.append("collection_name LIKE ?"); args.append(f"%{collection}%")
    clause = " AND ".join(where); db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM manuscript_fragments WHERE {clause}", args).fetchone()[0]
    pages = max(1, math.ceil(total / per_page)); page = min(page, pages)
    rows = db.execute(f"SELECT * FROM manuscript_fragments WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?",
                       args + [per_page, (page-1)*per_page]).fetchall()
    stats = {r["fragment_type"]: r["n"] for r in db.execute("SELECT fragment_type,COUNT(*) n FROM manuscript_fragments GROUP BY fragment_type")}
    total_all = db.execute("SELECT COUNT(*) FROM manuscript_fragments").fetchone()[0]
    collections = db.execute("SELECT DISTINCT collection_name FROM manuscript_fragments WHERE collection_name IS NOT NULL AND collection_name<>'' ORDER BY collection_name COLLATE NOCASE").fetchall()
    match_stats = db.execute("SELECT COUNT(*) total, SUM(review_status='pending') pending, SUM(review_status='accepted') accepted, SUM(review_status='rejected') rejected FROM fragment_matches").fetchone()
    return render_template("fragments/index.html", fragments=rows, query=q, kind=kind, stats=stats,
        total=total, total_all=total_all, page=page, pages=pages, sort=sort, collection=collection,
        collections=collections, match_stats=match_stats)

@fragments_bp.route("/health")
def health():
    try:
        get_db().execute("SELECT 1")
        return jsonify(status="ok", database="connected")
    except Exception:
        current_app.logger.exception("Health check failed")
        return jsonify(status="error", database="unavailable"), 503

@fragments_bp.route("/fragments/new", methods=["GET", "POST"])
def new_fragment():
    if request.method == "GET": return render_template("fragments/new.html", fragment=None, editing=False)
    form, image = _form_values(), request.files.get("image")
    error = _validate(form, image, required_image=True)
    if error:
        flash(error, "error"); return render_template("fragments/new.html", fragment=form, editing=False), 400
    filename = _save_image(image)
    try:
        db = get_db()
        db.execute("""INSERT INTO manuscript_fragments (title,fragment_identifier,description,page_number,manuscript_reference,transcription,image_filename,fragment_type,collection_name) VALUES(?,?,?,?,?,?,?,?,?)""",
            (form["title"], form["fragment_identifier"], form["description"], form["page_number"], form["manuscript_reference"], form["transcription"], filename, form["fragment_type"], form["collection_name"]))
        db.commit()
    except Exception:
        db.rollback(); path=os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
        if os.path.exists(path): os.remove(path)
        raise
    flash("Fragment saved successfully.", "success")
    return redirect(url_for("fragments.index"))

@fragments_bp.route("/fragments/<int:fragment_id>")
def fragment_detail(fragment_id):
    fragment = _fragment_or_404(fragment_id); db=get_db()
    matches = db.execute("""SELECT m.*, f.title, f.fragment_identifier, f.image_filename, f.fragment_type FROM fragment_matches m JOIN manuscript_fragments f ON f.id=m.candidate_fragment_id WHERE m.source_fragment_id=? ORDER BY m.score DESC""", (fragment_id,)).fetchall()
    dimensions = None
    try:
        with Image.open(os.path.join(current_app.config['UPLOAD_FOLDER'], fragment['image_filename'])) as im:
            dimensions = im.size
    except (OSError, ValueError):
        pass
    return render_template("fragments/detail.html", fragment=fragment, matches=matches, dimensions=dimensions)

@fragments_bp.route("/fragments/<int:fragment_id>/edit", methods=["GET", "POST"])
def edit_fragment(fragment_id):
    fragment=_fragment_or_404(fragment_id)
    if request.method == "GET": return render_template("fragments/new.html", fragment=fragment, editing=True)
    form,image=_form_values(),request.files.get("image"); error=_validate(form,image,current_id=fragment_id)
    if error:
        flash(error,"error"); return render_template("fragments/new.html", fragment={**form, "image_filename":fragment["image_filename"]}, editing=True),400
    db=get_db(); old_filename=fragment["image_filename"]; new_filename=None
    if image and image.filename: new_filename=_save_image(image)
    try:
        fields=(form["title"],form["fragment_identifier"],form["description"],form["page_number"],form["manuscript_reference"],form["transcription"],form["fragment_type"],form["collection_name"])
        if new_filename:
            db.execute("""UPDATE manuscript_fragments SET title=?,fragment_identifier=?,description=?,page_number=?,manuscript_reference=?,transcription=?,fragment_type=?,collection_name=?,image_filename=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""", fields+(new_filename,fragment_id))
        else:
            db.execute("""UPDATE manuscript_fragments SET title=?,fragment_identifier=?,description=?,page_number=?,manuscript_reference=?,transcription=?,fragment_type=?,collection_name=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""", fields+(fragment_id,))
        db.commit()
    except Exception:
        db.rollback()
        if new_filename:
            new_path=os.path.join(current_app.config["UPLOAD_FOLDER"],new_filename)
            if os.path.exists(new_path): os.remove(new_path)
        raise
    if new_filename:
        old_path=os.path.join(current_app.config["UPLOAD_FOLDER"],old_filename)
        if os.path.exists(old_path): os.remove(old_path)
    flash("Fragment details updated.","success")
    return redirect(url_for("fragments.fragment_detail",fragment_id=fragment_id))

@fragments_bp.get("/fragments/<int:fragment_id>/delete")
def confirm_delete(fragment_id):
    return render_template("fragments/delete.html", fragment=_fragment_or_404(fragment_id))

@fragments_bp.route("/fragments/<int:fragment_id>/delete", methods=["POST"])
def delete_fragment(fragment_id):
    row=_fragment_or_404(fragment_id); db=get_db()
    db.execute("DELETE FROM manuscript_fragments WHERE id=?",(fragment_id,)); db.commit()
    path=os.path.join(current_app.config["UPLOAD_FOLDER"],row["image_filename"])
    if os.path.exists(path): os.remove(path)
    flash("Fragment and its saved comparison records were deleted.","success")
    return redirect(url_for("fragments.index"))

@fragments_bp.route("/fragments/<int:fragment_id>/match", methods=["POST"])
def find_matches(fragment_id):
    source=_fragment_or_404(fragment_id); db=get_db(); folder=current_app.config["UPLOAD_FOLDER"]
    source_path=os.path.join(folder,source["image_filename"])
    if not os.path.isfile(source_path):
        flash("The source image is missing. Edit this record and upload it again.","error")
        return redirect(url_for("fragments.fragment_detail",fragment_id=fragment_id))
    try:
        weights = tuple(float(request.form.get(k, default)) for k,default in [('visual_weight',60),('text_weight',30),('metadata_weight',10)])
        if not all(math.isfinite(w) and 0 <= w <= 100 for w in weights) or not any(weights):
            raise ValueError
    except ValueError:
        flash("Enter weights between 0 and 100, with at least one positive weight.", "error")
        return redirect(url_for("fragments.fragment_detail",fragment_id=fragment_id))
    candidates=db.execute("SELECT * FROM manuscript_fragments WHERE id<>? ORDER BY id",(fragment_id,)).fetchall(); ranked=[]
    for candidate in candidates:
        candidate_path=os.path.join(folder,candidate["image_filename"])
        try: visual=similarity(source_path,candidate_path)
        except (OSError,ValueError):
            current_app.logger.warning("Skipping unreadable candidate fragment ID %s",candidate["id"]); continue
        text=text_similarity(source["transcription"],candidate["transcription"])
        metadata, keywords, page = metadata_evidence(source,candidate)
        score=weighted_score((visual,text,metadata),weights)
        if score is not None:
            ranked.append((candidate,score,visual,text,metadata,keywords,page))
    ranked.sort(key=lambda item:item[1],reverse=True)
    try:
        reviews = {r["candidate_fragment_id"]: (r["review_status"], r["review_notes"]) for r in db.execute("SELECT * FROM fragment_matches WHERE source_fragment_id=?", (fragment_id,))}
        db.execute("DELETE FROM fragment_matches WHERE source_fragment_id=?",(fragment_id,))
        for candidate,score,visual,text,metadata,keywords,page in ranked[:current_app.config.get("MAX_MATCH_CANDIDATES",10)]:
            db.execute("""INSERT INTO fragment_matches(source_fragment_id,candidate_fragment_id,score,visual_score,text_score,metadata_score,shared_keywords,page_score,method,review_status,review_notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (fragment_id,candidate["id"],score,visual,text,metadata,keywords,page,f"Visual/text/metadata weights: {weights}; available evidence normalized", *reviews.get(candidate["id"], ("pending", None))))
        db.commit()
    except Exception:
        db.rollback(); raise
    flash(f"Compared {len(ranked)} candidate fragments. Results are suggestions and require expert review.","success")
    return redirect(url_for("fragments.fragment_detail",fragment_id=fragment_id))

@fragments_bp.route("/matches/<int:match_id>/review",methods=["POST"])
def review_match(match_id):
    status=request.form.get("review_status",""); notes=request.form.get("review_notes","").strip()[:2000]
    if status not in ("pending","accepted","rejected"): abort(400)
    db=get_db(); match=db.execute("SELECT * FROM fragment_matches WHERE id=?",(match_id,)).fetchone()
    if match is None: abort(404)
    db.execute("UPDATE fragment_matches SET review_status=?,review_notes=? WHERE id=?",(status,notes,match_id)); db.commit()
    flash("Research review decision saved.","success")
    return redirect(url_for("fragments.fragment_detail",fragment_id=match["source_fragment_id"]))

@fragments_bp.route("/export.csv")
def export_csv():
    rows=get_db().execute("SELECT id,title,fragment_identifier,fragment_type,collection_name,page_number,manuscript_reference,description,transcription,image_filename,created_at,updated_at FROM manuscript_fragments ORDER BY id").fetchall()
    output=io.StringIO(newline=""); writer=csv.writer(output)
    writer.writerow(["id","title","fragment_identifier","fragment_type","collection_name","page_number","manuscript_reference","description","transcription","image_filename","created_at","updated_at"])
    for row in rows: writer.writerow([_csv_safe(v) for v in row])
    return Response("\ufeff"+output.getvalue(),mimetype="text/csv; charset=utf-8",headers={"Content-Disposition":"attachment; filename=manuscript_fragments.csv"})

@fragments_bp.route("/export/matches.csv")
def export_matches():
    rows=get_db().execute("""SELECT s.fragment_identifier source_id,c.fragment_identifier candidate_id,m.visual_score,m.text_score,m.score,m.review_status,m.review_notes,m.created_at FROM fragment_matches m JOIN manuscript_fragments s ON s.id=m.source_fragment_id JOIN manuscript_fragments c ON c.id=m.candidate_fragment_id ORDER BY m.score DESC""").fetchall()
    output=io.StringIO(newline=""); writer=csv.writer(output); writer.writerow(["source_identifier","candidate_identifier","visual_score","text_score","combined_score","review_status","review_notes","created_at"])
    for row in rows: writer.writerow([_csv_safe(v) for v in row])
    return Response("\ufeff"+output.getvalue(),mimetype="text/csv; charset=utf-8",headers={"Content-Disposition":"attachment; filename=fragment_match_results.csv"})

@fragments_bp.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(current_app.config["UPLOAD_FOLDER"],filename)
