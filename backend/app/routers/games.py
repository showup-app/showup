from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import Select, func, literal, or_, select, union_all
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbDep, OptionalUser
from app.models import Attendance, Follow, Game, GameStatus, Signup, SignupStatus, User
from app.reputation import (
    MARK_WINDOW_DAYS,
    effective_min_reputation,
    player_stats,
    recompute,
)
from app.schemas.game import (
    AttendanceIn,
    FollowingInGameOut,
    GameCreate,
    GameDetailOut,
    GameOut,
    GameSummaryOut,
    GameUpdate,
    PlayerOut,
)

router = APIRouter(prefix="/games", tags=["games"])

# How many followed players a card names before it falls back on the count.
FOLLOWING_NAMES_SHOWN = 2


# ---------- helpers ----------


def _get_game_or_404(db: DbDep, game_id: int, *, lock: bool = False) -> Game:
    stmt = select(Game).where(Game.id == game_id)
    if lock:
        # Row lock so two players cannot both take the last spot.
        stmt = stmt.with_for_update()
    game = db.scalar(stmt)
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found")
    return game


def _require_host(game: Game, user: User) -> None:
    if game.host_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the host can do this")


def _joined_count(db: DbDep, game_id: int) -> int:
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
    db: DbDep, user: User | None, game_ids: list[int]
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


def summaries(db: DbDep, stmt: Select[Any], user: User | None) -> list[GameSummaryOut]:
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


def _detail(db: DbDep, game_id: int, user: User | None) -> GameDetailOut:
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
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found")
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


# ---------- reading ----------


@router.get("", response_model=list[GameSummaryOut])
def list_games(
    db: DbDep,
    user: OptionalUser,
    sport: str | None = Query(None, description="Only this sport, case-insensitive"),
    location: str | None = Query(
        None,
        min_length=2,
        max_length=100,
        description="Only games whose venue or address contains this text, e.g. burnaby",
    ),
    include_past: bool = Query(False, description="Also return games that already started"),
    following: bool = Query(
        False,
        description="Only games where a player you follow is hosting or has joined. Needs a token",
    ),
) -> list[GameSummaryOut]:
    """Upcoming games, soonest first, each with its host, places left, the minimum that applies
    right now and, if a token is sent, whether the caller has joined and which players they
    follow are in it. Cancelled games are never listed."""
    stmt = select(Game).where(Game.status != GameStatus.CANCELLED).order_by(Game.starts_at)
    if following:
        if user is None:
            # "People I follow" has no meaning without a "me".
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Not authenticated",
                headers={"WWW-Authenticate": "Bearer"},
            )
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


@router.get("/{game_id}", response_model=GameDetailOut)
def get_game(game_id: int, db: DbDep, user: OptionalUser) -> GameDetailOut:
    """One game with its host, the players who have joined (oldest signup first), and the
    reputation requirement that applies right now."""
    return _detail(db, game_id, user)


# ---------- hosting ----------


@router.post("", status_code=status.HTTP_201_CREATED, response_model=GameOut)
def create_game(body: GameCreate, db: DbDep, user: CurrentUser) -> Game:
    """Post a game. The caller becomes the host."""
    game = Game(host_id=user.id, **body.model_dump())
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.patch("/{game_id}", response_model=GameOut)
def update_game(game_id: int, body: GameUpdate, db: DbDep, user: CurrentUser) -> Game:
    """Change a game's details. Host only. Cancelled or played games cannot change."""
    game = _get_game_or_404(db, game_id)
    _require_host(game, user)
    if game.status in (GameStatus.CANCELLED, GameStatus.PLAYED):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Game is {game.status.value}")
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Nothing to update")
    for field, value in changes.items():
        setattr(game, field, value)
    if "spots" in changes:
        game.status = (
            GameStatus.FULL if _joined_count(db, game.id) >= game.spots else GameStatus.OPEN
        )
    db.commit()
    db.refresh(game)
    return game


@router.post("/{game_id}/cancel", response_model=GameOut)
def cancel_game(game_id: int, db: DbDep, user: CurrentUser) -> Game:
    """Cancel a game. Host only. The row stays so players can be told later."""
    game = _get_game_or_404(db, game_id)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game is already cancelled")
    if game.status == GameStatus.PLAYED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game has already been played")
    game.status = GameStatus.CANCELLED
    db.commit()
    db.refresh(game)
    return game


# ---------- playing ----------
# Join, leave and remove player written with AI assistance (Claude)


@router.post("/{game_id}/join", status_code=status.HTTP_201_CREATED, response_model=GameDetailOut)
def join_game(game_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Take a spot. Rejected when the game is full, cancelled, started, or below your reputation."""
    game = _get_game_or_404(db, game_id, lock=True)
    if game.host_id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Hosts are already in their own game")
    if game.status == GameStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game is cancelled")
    if game.starts_at <= datetime.now(UTC):
        raise HTTPException(status.HTTP_409_CONFLICT, "Game has already started")
    required = effective_min_reputation(game)
    if user.reputation < required:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"This game needs a reputation of {required}; yours is {user.reputation}",
        )

    signup = db.scalar(select(Signup).where(Signup.game_id == game.id, Signup.user_id == user.id))
    if signup is not None and signup.status == SignupStatus.JOINED:
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already joined this game")
    if signup is not None and signup.status == SignupStatus.REMOVED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The host removed you from this game")

    joined = _joined_count(db, game.id)
    if joined >= game.spots:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game is full")

    if signup is None:
        db.add(Signup(game_id=game.id, user_id=user.id, status=SignupStatus.JOINED))
    else:
        signup.status = SignupStatus.JOINED
    if joined + 1 >= game.spots:
        game.status = GameStatus.FULL
    db.commit()
    return _detail(db, game.id, user)


@router.delete("/{game_id}/join", response_model=GameDetailOut)
def leave_game(game_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Give up your spot. Frees the game if it was full. Not after kickoff: the roster freezes
    so the host can mark who showed up."""
    game = _get_game_or_404(db, game_id, lock=True)
    if game.starts_at <= datetime.now(UTC):
        raise HTTPException(status.HTTP_409_CONFLICT, "Game has already started")
    signup = db.scalar(
        select(Signup).where(
            Signup.game_id == game.id,
            Signup.user_id == user.id,
            Signup.status == SignupStatus.JOINED,
        )
    )
    if signup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "You are not in this game")
    db.delete(signup)
    if game.status == GameStatus.FULL:
        game.status = GameStatus.OPEN
    db.commit()
    return _detail(db, game.id, user)


@router.delete("/{game_id}/players/{user_id}", response_model=GameDetailOut)
def remove_player(game_id: int, user_id: int, db: DbDep, user: CurrentUser) -> GameDetailOut:
    """Host takes a player off the roster. The signup is kept as removed, so the player cannot
    rejoin and the history shows a removal rather than a leave. Not after kickoff: the roster
    freezes so the host can mark who showed up."""
    game = _get_game_or_404(db, game_id, lock=True)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game is cancelled")
    if game.starts_at <= datetime.now(UTC):
        raise HTTPException(status.HTTP_409_CONFLICT, "Game has already started")
    signup = db.scalar(
        select(Signup).where(
            Signup.game_id == game.id,
            Signup.user_id == user_id,
            Signup.status == SignupStatus.JOINED,
        )
    )
    if signup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That player is not in this game")
    signup.status = SignupStatus.REMOVED
    if game.status == GameStatus.FULL:
        game.status = GameStatus.OPEN
    db.commit()
    return _detail(db, game.id, user)


# ---------- after the game ----------
# Attendance marking written with AI assistance (Claude)


@router.post("/{game_id}/attendance", response_model=GameDetailOut)
def mark_attendance(
    game_id: int, body: AttendanceIn, db: DbDep, user: CurrentUser
) -> GameDetailOut:
    """Host records who showed up. Only after kickoff and within the marking window; marks can
    be changed inside the window. The first mark sets the game to played, and every marked
    player's reputation is recomputed."""
    game = _get_game_or_404(db, game_id, lock=True)
    _require_host(game, user)
    if game.status == GameStatus.CANCELLED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game is cancelled")
    now = datetime.now(UTC)
    if now < game.starts_at:
        raise HTTPException(status.HTTP_409_CONFLICT, "Game has not started yet")
    if now > game.starts_at + timedelta(days=MARK_WINDOW_DAYS):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Attendance can only be marked within {MARK_WINDOW_DAYS} days of kickoff",
        )

    roster = set(
        db.scalars(
            select(Signup.user_id).where(
                Signup.game_id == game.id, Signup.status == SignupStatus.JOINED
            )
        )
    )
    strangers = sorted(m.user_id for m in body.marks if m.user_id not in roster)
    if strangers:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Not on the roster: " + ", ".join(map(str, strangers)),
        )

    existing = {
        a.user_id: a for a in db.scalars(select(Attendance).where(Attendance.game_id == game.id))
    }
    marked_ids = [m.user_id for m in body.marks]
    players = {p.id: p for p in db.scalars(select(User).where(User.id.in_(marked_ids)))}
    rows: dict[int, Attendance] = {}
    for mark in body.marks:
        row = existing.get(mark.user_id)
        if row is None:
            row = Attendance(
                game_id=game.id,
                user_id=mark.user_id,
                showed_up=mark.showed_up,
                marked_by=user.id,
                marked_at=now,
                reputation_before=players[mark.user_id].reputation,
            )
            db.add(row)
        else:
            row.showed_up = mark.showed_up
            row.marked_by = user.id
            row.marked_at = now
        rows[mark.user_id] = row
    game.status = GameStatus.PLAYED
    db.flush()
    for user_id, row in rows.items():
        row.reputation_after = recompute(db, players[user_id])
    db.commit()
    return _detail(db, game.id, user)
