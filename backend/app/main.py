from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import engine, Base, SessionLocal, run_startup_migrations
from app.models import (
    AgentEvaluation,
    CategoryAssignmentFile,
    EvaluationCriterion,
    EvaluationResult,
    EvaluationRun,
    Submission,
    TechStack,
    User,
)
from app.routes.user_routes import ensure_supervisor_account, router as user_router
from app.routes import tech_stack_routes
from app.routes import submission_routes
from app.routes import evaluation_routes

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)
run_startup_migrations()
with SessionLocal() as db:
    ensure_supervisor_account(db)

app.include_router(user_router)
app.include_router(tech_stack_routes.router)
app.include_router(submission_routes.router)
app.include_router(evaluation_routes.router)


@app.get("/")
def home():
    return {"message": "AutoEval backend is running"}
