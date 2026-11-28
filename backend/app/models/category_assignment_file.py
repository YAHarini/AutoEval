from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func

from app.database import Base


class CategoryAssignmentFile(Base):
    __tablename__ = "category_assignment_files"

    id = Column(Integer, primary_key=True, index=True)
    tech_stack_id = Column(Integer, ForeignKey("tech_stacks.id"), nullable=False, index=True)
    file_path = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    relative_path = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
