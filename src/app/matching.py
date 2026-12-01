"""Explainable baseline matching; scores are suggestions, not historical proof."""
import math
import os
from difflib import SequenceMatcher
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

DESCRIPTOR_SIZE = 64
MAX_IMAGE_SIZE = 768

def validate_image(path):
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Image file not found: {path}")
    try:
        with Image.open(path) as im:
            im.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f"Invalid or unreadable image: {path}") from exc

def image_descriptor(path, size=DESCRIPTOR_SIZE):
    validate_image(path)
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("L")
        image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE))
        image = ImageOps.fit(image, (size, size))
        # Edge map is a lightweight, explainable baseline rather than an ML model.
        edges = image.filter(ImageFilter.FIND_EDGES)
        pixels = [float(p) for p in edges.getdata()]
    if not pixels:
        return []
    mean = sum(pixels) / len(pixels)
    centered = [p - mean for p in pixels]
    norm = math.sqrt(sum(v * v for v in centered))
    return [v / norm for v in centered] if norm else [0.0] * len(centered)

def cosine_similarity(a, b):
    if len(a) != len(b):
        raise ValueError("Descriptors must have equal lengths.")
    if not a:
        return 0.0
    na = math.sqrt(sum(x*x for x in a)); nb = math.sqrt(sum(y*y for y in b))
    if na == 0 or nb == 0:
        return 100.0 if a == b else 0.0
    cosine = max(-1.0, min(1.0, sum(x*y for x, y in zip(a, b)) / (na*nb)))
    return round(max(0.0, cosine) * 100.0, 2)

def similarity(path_a, path_b):
    return cosine_similarity(image_descriptor(path_a), image_descriptor(path_b))

def text_similarity(text_a, text_b):
    a = " ".join((text_a or "").casefold().split())
    b = " ".join((text_b or "").casefold().split())
    if not a or not b:
        return None
    return round(SequenceMatcher(None, a, b, autojunk=False).ratio() * 100.0, 2)

def combined_similarity(visual_score, text_score):
    if text_score is None:
        return round(float(visual_score), 2)
    return round((0.70 * float(visual_score)) + (0.30 * float(text_score)), 2)
