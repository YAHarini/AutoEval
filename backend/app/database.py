import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")

DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def run_startup_migrations():
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    if "submissions" not in tables:
        return

    existing_columns = {column["name"] for column in inspector.get_columns("submissions")}
    statements = []

    if "source_type" not in existing_columns:
        statements.append(
            "ALTER TABLE submissions ADD COLUMN source_type VARCHAR(50) NOT NULL DEFAULT 'github'"
        )
    if "title" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN title VARCHAR(150) NULL")
    if "description" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN description TEXT NULL")
    if "original_filename" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN original_filename VARCHAR(255) NULL")
    if "report_file_path" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN report_file_path VARCHAR(255) NULL")
    if "report_original_filename" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN report_original_filename VARCHAR(255) NULL")
    if "created_at" not in existing_columns:
        statements.append(
            "ALTER TABLE submissions ADD COLUMN created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"
        )
    if "updated_at" not in existing_columns:
        statements.append(
            "ALTER TABLE submissions ADD COLUMN updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP"
        )
    if "is_approved" not in existing_columns:
        statements.append(
            "ALTER TABLE submissions ADD COLUMN is_approved BOOLEAN NOT NULL DEFAULT FALSE"
        )
    if "approved_by_user_id" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN approved_by_user_id INTEGER NULL")
    if "approved_at" not in existing_columns:
        statements.append("ALTER TABLE submissions ADD COLUMN approved_at DATETIME NULL")

    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))

        if "agent_evaluations" in tables:
            agent_columns = {column["name"] for column in inspector.get_columns("agent_evaluations")}
            if "tool_usage" not in agent_columns:
                connection.execute(
                    text("ALTER TABLE agent_evaluations ADD COLUMN tool_usage TEXT NULL")
                )

        if "submission_files" in tables:
            submission_file_columns = {column["name"] for column in inspector.get_columns("submission_files")}
            if "relative_path" not in submission_file_columns:
                connection.execute(
                    text("ALTER TABLE submission_files ADD COLUMN relative_path VARCHAR(500) NULL")
                )

        if "evaluation_runs" in tables:
            evaluation_run_columns = {column["name"] for column in inspector.get_columns("evaluation_runs")}
            if "failure_reason" not in evaluation_run_columns:
                connection.execute(
                    text("ALTER TABLE evaluation_runs ADD COLUMN failure_reason TEXT NULL")
                )

        if "evaluation_results" in tables:
            evaluation_result_columns = {column["name"] for column in inspector.get_columns("evaluation_results")}
            if "status" not in evaluation_result_columns:
                connection.execute(
                    text("ALTER TABLE evaluation_results ADD COLUMN status VARCHAR(50) NOT NULL DEFAULT 'not_started'")
                )
            if "overall_confidence" not in evaluation_result_columns:
                connection.execute(
                    text("ALTER TABLE evaluation_results ADD COLUMN overall_confidence VARCHAR(20) NULL")
                )
            if "failure_reason" not in evaluation_result_columns:
                connection.execute(
                    text("ALTER TABLE evaluation_results ADD COLUMN failure_reason TEXT NULL")
                )
            if "updated_at" not in evaluation_result_columns:
                connection.execute(
                    text(
                        "ALTER TABLE evaluation_results ADD COLUMN updated_at DATETIME NOT NULL "
                        "DEFAULT CURRENT_TIMESTAMP"
                    )
                )

        if "evaluation_criteria" in tables:
            criteria_columns = {column["name"] for column in inspector.get_columns("evaluation_criteria")}
            if "source_scope" in criteria_columns:
                connection.execute(text("ALTER TABLE evaluation_criteria DROP COLUMN source_scope"))
            if "is_required" in criteria_columns:
                connection.execute(text("ALTER TABLE evaluation_criteria DROP COLUMN is_required"))

        if "tech_stacks" in tables:
            tech_stack_columns = {column["name"] for column in inspector.get_columns("tech_stacks")}
            if "allowed_file_types" not in tech_stack_columns:
                connection.execute(
                    text(
                        "ALTER TABLE tech_stacks ADD COLUMN allowed_file_types TEXT NULL"
                    )
                )
                connection.execute(
                    text(
                        "UPDATE tech_stacks SET allowed_file_types = "
                        "'.py,.ipynb,.md,.txt,.pdf,.docx,.csv,.json,.js,.jsx,.ts,.tsx,.java,.c,.cpp,.cs,.html,.css,.sql' "
                        "WHERE allowed_file_types IS NULL"
                    )
                )

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
