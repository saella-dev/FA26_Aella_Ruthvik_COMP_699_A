"""Explainable baseline matching; scores are suggestions, not historical proof."""

import math
import os
import re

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
        raise ValueError(
            f"Invalid or unreadable image: {path}"
        ) from exc


def image_descriptor(path, size=DESCRIPTOR_SIZE):
    validate_image(path)

    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("L")

        image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE))

        image = ImageOps.fit(image, (size, size))

        edges = image.filter(ImageFilter.FIND_EDGES)

        if hasattr(edges, "get_flattened_data"):
            pixels = [
                float(p) for p in edges.get_flattened_data()
            ]
        else:
            pixels = [
                float(p) for p in edges.getdata()
            ]

    if not pixels:
        return []

    mean = sum(pixels) / len(pixels)

    centered = [p - mean for p in pixels]

    norm = math.sqrt(
        sum(v * v for v in centered)
    )

    if norm:
        return [v / norm for v in centered]

    return [0.0] * len(centered)


def cosine_similarity(a, b):
    if len(a) != len(b):
        raise ValueError(
            "Descriptors must have equal lengths."
        )

    if not a:
        return 0.0

    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))

    if na == 0 or nb == 0:
        return 100.0 if a == b else 0.0

    dot_product = sum(
        x * y for x, y in zip(a, b)
    )

    cosine = dot_product / (na * nb)

    cosine = max(-1.0, min(1.0, cosine))

    return round(max(0.0, cosine) * 100.0, 2)


def similarity(path_a, path_b):
    descriptor_a = image_descriptor(path_a)
    descriptor_b = image_descriptor(path_b)

    return cosine_similarity(
        descriptor_a,
        descriptor_b,
    )


def text_similarity(text_a, text_b):
    a = " ".join(
        (text_a or "").casefold().split()
    )

    b = " ".join(
        (text_b or "").casefold().split()
    )

    if not a or not b:
        return None

    score = SequenceMatcher(
        None,
        a,
        b,
        autojunk=False,
    ).ratio()

    return round(score * 100.0, 2)


def combined_similarity(visual_score, text_score):
    if text_score is None:
        return round(float(visual_score), 2)

    score = (
        (0.70 * float(visual_score))
        + (0.30 * float(text_score))
    )

    return round(score, 2)


def metadata_evidence(a, b):
    fields = (
        "manuscript_reference",
        "collection_name",
        "title",
    )

    comparisons = []

    for field in fields:
        value_a = (a[field] or "").strip().casefold()
        value_b = (b[field] or "").strip().casefold()

        if value_a and value_b:
            score = 100.0 if value_a == value_b else 0.0
            comparisons.append(score)

    pa = (a["page_number"] or "").strip()
    pb = (b["page_number"] or "").strip()

    page = None

    if (
        pa.isdecimal()
        and pb.isdecimal()
        and len(pa) < 10
        and len(pb) < 10
    ):
        page = 100.0 / (
            1 + abs(int(pa) - int(pb))
        )

    if page is not None:
        comparisons.append(page)

    words_a = set(
        re.findall(
            r"\w+",
            (a["transcription"] or "").casefold(),
        )
    )

    words_b = set(
        re.findall(
            r"\w+",
            (b["transcription"] or "").casefold(),
        )
    )

    keywords = sorted(words_a & words_b)

    metadata_score = (
        round(sum(comparisons) / len(comparisons), 2)
        if comparisons
        else None
    )

    return (
        metadata_score,
        ", ".join(keywords),
        page,
    )


def weighted_score(scores, weights):
    available = [
        (score, weight)
        for score, weight in zip(scores, weights)
        if score is not None and weight > 0
    ]

    if not available:
        return None

    total_score = sum(
        score * weight
        for score, weight in available
    )

    total_weight = sum(
        weight
        for _, weight in available
    )

    return round(total_score / total_weight, 2)