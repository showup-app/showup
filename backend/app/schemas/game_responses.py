from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import GameStatus


class GameOut(BaseModel):
    """A game row. What POST, PATCH and cancel return."""

    # Lets FastAPI build this straight from a Game ORM object.
    model_config = ConfigDict(from_attributes=True)

    id: int
    host_id: int
    sport: str
    venue: str
    address: str
    starts_at: datetime
    duration_minutes: int
    spots: int
    # Sent as a number (5.0), not a string, so the app can show it without parsing.
    cost: float = Field(description="Total venue cost entered by host. 0 = free")
    min_reputation: int
    fallback_min_reputation: int | None
    fallback_hours_before_start: int | None
    status: GameStatus = Field(
        description="open = taking players, full = no spots left, cancelled = hidden from lists, "
        "played = kickoff passed and the host has marked attendance"
    )
    updated_at: datetime


class PlayerOut(BaseModel):
    """A player on a game's roster. Only what the Game Details screen shows."""

    id: int
    name: str
    reputation: int
    # Games this player was marked present at. With is_new, it tells a host how much to
    # trust the reputation number.
    games_played: int = Field(description="Games this player was marked present at")
    # True until the player has enough marked or hosted games; the app then shows "New"
    # instead of the score.
    is_new: bool = Field(
        description="True until 3 marked or hosted games; the app shows 'New' instead of the score"
    )
    showed_up: bool | None = Field(
        default=None,
        description="The host's mark: true showed up, false no-show, null not marked yet",
    )
    reputation_change: int | None = Field(
        default=None,
        description="What this game did to the player's reputation, e.g. -25. Null until marked",
    )


class FollowingInGameOut(BaseModel):
    """The players the caller follows who are in a game, as its host or on its roster."""

    count: int = Field(default=0, description="How many players the caller follows are in it")
    names: list[str] = Field(
        default_factory=list,
        description="Up to two of their names for the card: the host first, then oldest signup "
        "first. Use count for 'and 3 more'",
    )


class GameSummaryOut(GameOut):
    """A game as the Explore list shows it: the row plus its host and the places left.

    `spots` is the number of player places the host offers, not counting the host.
    `spots_left` is `spots` minus the players who have joined.
    """

    host_name: str
    host_reputation: int
    spots_left: int = Field(description="spots minus the players who have joined")
    cost_per_player: float = Field(
        description="cost divided by spots + 1(counting host). Stays the same even if "
        "the players join or leave. It changes only if the host edits cost or spots"
    )
    effective_min_reputation: int = Field(
        description="The requirement that applies right now: min_reputation, or the fallback "
        "once its window has started"
    )
    joined: bool = Field(
        description="True when the caller's Bearer token belongs to a player on this roster. "
        "Always false without a token"
    )
    marked_count: int = Field(
        default=0, description="Players the host has marked, present or not. 0 until marking"
    )
    showed_up_count: int = Field(default=0, description="Players the host marked as present")
    my_showed_up: bool | None = Field(
        default=None,
        description="The host's mark for the caller: true showed up, false no-show, null not "
        "marked or no token",
    )
    my_reputation_change: int | None = Field(
        default=None,
        description="What this game did to the caller's reputation. Null until marked or no token",
    )
    following_in_game: FollowingInGameOut = Field(
        default_factory=FollowingInGameOut,
        description="Players the caller follows who host or have joined this game. Count 0 and "
        "no names without a token",
    )


class GameDetailOut(GameSummaryOut):
    """A single game with its roster."""

    players: list[PlayerOut] = Field(description="Players who have joined, oldest signup first")


class MyGamesOut(BaseModel):
    """GET /me/games. Two lists so the My Games screen maps straight to its tabs."""

    hosting: list[GameSummaryOut] = Field(description="Games I host, soonest first")
    joined: list[GameSummaryOut] = Field(description="Games I have a spot in, soonest first")
