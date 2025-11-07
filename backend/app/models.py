from sqlalchemy import Column, Integer, String, LargeBinary
from .database import Base


class Video(Base):
    __tablename__ = "videos"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    mimetype = Column(String, nullable=False)
    storage_path = Column(String, nullable=False)
    iv_hex = Column(String, nullable=False)
    hmac_hex = Column(String, nullable=False)


