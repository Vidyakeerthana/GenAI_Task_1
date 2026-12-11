"""Generator-based efficient social media feed loading."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from intrasocial.database import get_connection
from intrasocial.models import Post


def stream_feed_posts(
    viewer_id: int,
    batch_size: int = 5,
    category: str | None = None,
    search_query: str | None = None,
    start_offset: int = 0,
    db_path: Path | None = None,
) -> Iterator[list[Post]]:
    """
    Lazily yield batches of Post objects from SQLite without loading the entire feed.
    Each iteration executes a bounded LIMIT/OFFSET query for memory efficiency.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    offset = max(0, start_offset)
    filters: list[str] = []
    params: list[object] = [viewer_id]

    if category and category != "All":
        filters.append("p.category = ?")
        params.append(category)

    if search_query and search_query.strip():
        like_term = f"%{search_query.strip()}%"
        filters.append("(p.title LIKE ? OR p.content LIKE ? OR u.display_name LIKE ?)")
        params.extend([like_term, like_term, like_term])

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    base_sql = f"""
        SELECT
            p.id,
            p.author_id,
            p.title,
            p.content,
            p.category,
            p.likes,
            p.created_at,
            u.username AS author_username,
            u.display_name AS author_display_name,
            u.department AS author_department,
            (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count,
            EXISTS(
                SELECT 1 FROM post_likes pl
                WHERE pl.post_id = p.id AND pl.user_id = ?
            ) AS liked_by_me
        FROM posts p
        JOIN users u ON u.id = p.author_id
        {where_clause}
        ORDER BY p.created_at DESC, p.id DESC
        LIMIT ? OFFSET ?
    """

    with get_connection(db_path) as conn:
        while True:
            rows = conn.execute(base_sql, (*params, batch_size, offset)).fetchall()
            if not rows:
                break
            batch = [Post.from_row(row) for row in rows]
            yield batch
            if len(batch) < batch_size:
                break
            offset += batch_size


def load_feed_slice(
    viewer_id: int,
    limit: int = 10,
    offset: int = 0,
    category: str | None = None,
    search_query: str | None = None,
    db_path: Path | None = None,
) -> tuple[list[Post], bool]:
    """
    Consume the feed generator for a requested slice and indicate if more posts exist.
    """
    gen = stream_feed_posts(
        viewer_id=viewer_id,
        batch_size=limit + 1,
        category=category,
        search_query=search_query,
        start_offset=offset,
        db_path=db_path,
    )
    batch = next(gen, [])
    has_more = len(batch) > limit
    return batch[:limit], has_more
