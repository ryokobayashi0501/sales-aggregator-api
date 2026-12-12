from datetime import date, datetime

from sqlalchemy import Date, DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Sale(Base):
    """売上明細（取り込み元の形式の違いを吸収した、共通の形）"""

    __tablename__ = "sales"
    __table_args__ = (
        # 同じファイルを2回取り込んでも、同じ明細が二重に入らないようにする
        UniqueConstraint("source", "order_id", "line_no", name="uq_sales_source_order_line"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20))  # pos / ec
    order_id: Mapped[str] = mapped_column(String(64))
    line_no: Mapped[int] = mapped_column(Integer)
    store: Mapped[str] = mapped_column(String(100), index=True)
    sold_on: Mapped[date] = mapped_column(Date, index=True)
    product: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[int] = mapped_column(Integer)
    amount: Mapped[int] = mapped_column(Integer)
    imported_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
