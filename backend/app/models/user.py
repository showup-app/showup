# Portions of this file were generated with AI assistance (Claude) and human-reviewed afterwards

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

if TYPE_CHECKING:
    from app.models.game import Game
    from app.models.signup import Signup


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    # Show-up rate, 0 to 100. Everyone starts at 100 and is shown as "New" until they have
    # history; see app/reputation.py for the formula and the cushion.
    reputation: Mapped[int] = mapped_column(default=100, server_default="100")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    hosted_games: Mapped[list[Game]] = relationship(back_populates="host")
    signups: Mapped[list[Signup]] = relationship(back_populates="user")
