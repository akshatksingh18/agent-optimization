"""Pagination rules for list endpoints."""

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


def page_bounds(page: int, size: int | None) -> tuple[int, int]:
    size = DEFAULT_PAGE_SIZE if size is None else max(1, min(size, MAX_PAGE_SIZE))
    start = max(page - 1, 0) * size
    return start, start + size
