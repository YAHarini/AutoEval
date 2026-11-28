from sqlalchemy import Column, Integer, String, Text
from app.database import Base

class TechStack(Base):
    __tablename__ = "tech_stacks"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True)
    description = Column(String(255))
    allowed_file_types = Column(Text, nullable=True)
