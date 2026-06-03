from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.therapy import Therapy


class AtcCode(Base):
    """ATC code reference table.

    id_atc is the primary key because the same ATC code or the same DCI can appear more than once.
    """

    __tablename__ = "atc_codes"

    id_atc: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    atc: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    dci: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    niveau_2: Mapped[str] = mapped_column(
        ForeignKey("therapies.niveau_2", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    therapy: Mapped["Therapy"] = relationship(back_populates="atc_codes")