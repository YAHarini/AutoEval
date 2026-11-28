from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from app.database import Base

class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("user_id", "tech_stack_id", name="uq_submission_user_category"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    tech_stack_id = Column(Integer, ForeignKey("tech_stacks.id"))
    source_type = Column(String(50), default="github", nullable=False)
    title = Column(String(150), nullable=True)
    description = Column(Text, nullable=True)

    github_link = Column(String(255), nullable=True)
    file_path = Column(String(255), nullable=True)
    original_filename = Column(String(255), nullable=True)
    report_file_path = Column(String(255), nullable=True)
    report_original_filename = Column(String(255), nullable=True)
    sharepoint_link = Column(String(255), nullable=True)

    status = Column(String(50), default="pending")
    is_approved = Column(Boolean, default=False, nullable=False)
    approved_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
