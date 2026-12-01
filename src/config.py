import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "development-only-change-me")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "tif", "tiff", "webp"}
    PAGE_SIZE = 12
    MAX_MATCH_CANDIDATES = 10
