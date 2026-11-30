"""Game queries

Each function takes a database session and returns data,
or raises a domain error from app.errors.
"""

from typing import Any

from sqlalchemy import Select, func, literal, or_, select, union_all
from sqlalchemy.orm import Session, selectinload

from app.errors import NotFoundError
from app.models import Attendance, Follow, Game, GameStatus, Signup, SignupStatus, User
from app.reputation import effective_min_reputation, player_stats
from app.schemas.game_responses import (
    FollowingInGameOut,
    GameDetailOut,
    GameOut,
    GameSummaryOut,
    PlayerOut,
)

# How many followed players a card names before it falls back on the count.
FOLLOWING_NAMES_SHOWN = 2


def get_game_or_404(db: Session, game_id: int, *, lock: bool = False) -> Game:
    stmt = select(Game).where(Game.id == game_id)
    if lock:
        # Row lock so two players cannot both take the last spot.
        stmt = stmt.with_for_update()
    game = db.scalar(stmt)
    if game is None:
        raise NotFoundError("Game not found")
    return game


def joined_count(db: Session, game_id: int) -> int:
    stmt = (
        select(func.count())
        .select_from(Signup)
        .where(Signup.game_id == game_id, Signup.status == SignupStatus.JOINED)
    )
    return db.scalar(stmt) or 0


def _change(mark: Attendance | None) -> int | None:
    """What a game did to a player's reputation, from the before/after stored at mark time."""
    if mark is None or mark.reputation_before is None or mark.reputation_after is None:
        return None
    return mark.reputation_after - mark.reputation_before


def _summary(
    game: Game,
    joined_count: int,
    joined: bool,
    marked: int = 0,
    showed_up: int = 0,
    my_showed_up: bool | None = None,
    my_reputation_change: int | None = None,
) -> GameSummaryOut:
    """The list row for a game whose host is already loaded."""
    return GameSummaryOut(
        **GameOut.model_validate(game).model_dump(),
        host_name=game.host.name,
        host_reputation=game.host.reputation,
        spots_left=max(game.spots - joined_count, 0),
        cost_per_player=round(float(game.cost) / (game.spots + 1), 2),
        effective_min_reputation=effective_min_reputation(game),
        joined=joined,
        marked_count=marked,
        showed_up_count=showed_up,
        my_showed_up=my_showed_up,
        my_reputation_change=my_reputation_change,
    )


# Following filter and following_in_game written with AI assistance (Claude)
def _followees(user: User) -> Select[int]:
    """Ids of the players this user follows, as a subquery to use with IN."""
    return select(Follow.followee_id).where(Follow.follower_id == user.id)


def _following_in_games(
    db: Session, user: User | None, game_ids: list[int]
) -> dict[int, FollowingInGameOut]:
    """game id -> the players `user` follows who are in that game, as host or with a joined
    signup. One query however many games; games with nobody are left out of the result."""
    if user is None or not game_ids:
        return {}
    followees = _followees(user)
    # Columns are (game, rank, position, name) so a plain sort puts the host first and then
    # the players in the order they signed up.
    hosts = (
        select(Game.id, literal(0), Game.id, User.name)
        .join(User, User.id == Game.host_id)
        .where(Game.id.in_(game_ids), Game.host_id.in_(followees))
    )
    players = (
        select(Signup.game_id, literal(1), Signup.id, User.name)
        .join(User, User.id == Signup.user_id)
        .where(
            Signup.game_id.in_(game_ids),
            Signup.status == SignupStatus.JOINED,
            Signup.user_id.in_(followees),
        )
    )
    names: dict[int, list[str]] = {}
    for game_id, _rank, _position, name in sorted(db.execute(union_all(hosts, players)).all()):
        names.setdefault(game_id, []).append(name)
    return {
        game_id: FollowingInGameOut(count=len(found), names=found[:FOLLOWING_NAMES_SHOWN])
        for game_id, found in names.items()
    }


def summaries(db: Session, stmt: Select[Any], user: User | None) -> list[GameSummaryOut]:
    """Run a select(Game) and build list rows. Grouped counts of joined players and of
    attendance marks are joined in and, when a user is known, that user's own signup and mark,
    so any list is two queries (games + hosts) however long it gets, plus one more for a
    signed-in user: which of the players they follow are in these games."""
    counts = (
        select(Signup.game_id, func.count().label("joined"))
        .where(Signup.status == SignupStatus.JOINED)
        .group_by(Signup.game_id)
        .subquery()
    )
    marks = (
        select(
            Attendance.game_id,
            func.count().label("marked"),
            func.count().filter(Attendance.showed_up.is_(True)).label("showed_up"),
        )
        .group_by(Attendance.game_id)
        .subquery()
    )
    stmt = (
        stmt.add_columns(
            func.coalesce(counts.c.joined, 0),
            func.coalesce(marks.c.marked, 0),
            func.coalesce(marks.c.showed_up, 0),
        )
        .outerjoin(counts, counts.c.game_id == Game.id)
        .outerjoin(marks, marks.c.game_id == Game.id)
        .options(selectinload(Game.host))
    )
    if user is None:
        return [
            _summary(game, count, False, marked, showed)
            for game, count, marked, showed in db.execute(stmt)
        ]
    mine = (
        select(Signup.game_id)
        .where(Signup.user_id == user.id, Signup.status == SignupStatus.JOINED)
        .subquery()
    )
    my_mark = (
        select(
            Attendance.game_id,
            Attendance.showed_up,
            (Attendance.reputation_after - Attendance.reputation_before).label("change"),
        ).where(Attendance.user_id == user.id)
    ).subquery()
    stmt = (
        stmt.add_columns(mine.c.game_id.is_not(None), my_mark.c.showed_up, my_mark.c.change)
        .outerjoin(mine, mine.c.game_id == Game.id)
        .outerjoin(my_mark, my_mark.c.game_id == Game.id)
    )
    rows = [
        _summary(game, count, bool(joined), marked, showed, my_showed_up, change)
        for game, count, marked, showed, joined, my_showed_up, change in db.execute(stmt)
    ]
    following = _following_in_games(db, user, [row.id for row in rows])
    for row in rows:
        if row.id in following:
            row.following_in_game = following[row.id]
    return rows


def game_detail(db: Session, game_id: int, user: User | None) -> GameDetailOut:
    stmt = (
        select(Game)
        .where(Game.id == game_id)
        .options(
            selectinload(Game.host),
            selectinload(Game.signups).selectinload(Signup.user),
            selectinload(Game.attendance),
        )
    )
    game = db.scalar(stmt)
    if game is None:
        raise NotFoundError("Game not found")
    joined = sorted(
        (s for s in game.signups if s.status == SignupStatus.JOINED),
        key=lambda s: (s.created_at, s.id),
    )
    stats = player_stats(db, [s.user_id for s in joined])
    marks = {a.user_id: a for a in game.attendance}
    players = [
        PlayerOut(
            id=s.user.id,
            name=s.user.name,
            reputation=s.user.reputation,
            games_played=stats[s.user_id]["games_played"],
            is_new=stats[s.user_id]["is_new"],
            showed_up=marks[s.user_id].showed_up if s.user_id in marks else None,
            reputation_change=_change(marks.get(s.user_id)),
        )
        for s in joined
    ]
    joined_here = user is not None and any(s.user_id == user.id for s in joined)
    detail = GameDetailOut(
        **_summary(game, len(players), joined_here).model_dump(),
        players=players,
    )
    following = _following_in_games(db, user, [game.id])
    if game.id in following:
        detail.following_in_game = following[game.id]
    return detail


def _escape_like(text: str) -> str:
    r"""Treat %, _ and \ in user input as literal characters inside a LIKE pattern."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_games(
    db: Session,
    user: User | None,
    *,
    sport: str | None,
    location: str | None,
    include_past: bool,
    following: bool,
) -> list[GameSummaryOut]:
    """Upcoming games, soonest first, narrowed by the filters. `following` keeps only games where
    a player `user` follows hosts or has joined; the router makes sure a user is signed in."""
    stmt = select(Game).where(Game.status != GameStatus.CANCELLED).order_by(Game.starts_at)
    if following and user is not None:
        followees = _followees(user)
        joined_by_followee = select(Signup.game_id).where(
            Signup.status == SignupStatus.JOINED, Signup.user_id.in_(followees)
        )
        stmt = stmt.where(or_(Game.host_id.in_(followees), Game.id.in_(joined_by_followee)))
    if sport:
        stmt = stmt.where(func.lower(Game.sport) == sport.lower())
    if location:
        pattern = f"%{_escape_like(location)}%"
        stmt = stmt.where(
            or_(Game.venue.ilike(pattern, escape="\\"), Game.address.ilike(pattern, escape="\\"))
        )
    if not include_past:
        stmt = stmt.where(Game.starts_at >= func.now())
    return summaries(db, stmt, user)
