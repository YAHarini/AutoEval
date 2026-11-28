from typing import Literal

from pydantic import BaseModel, EmailStr

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: Literal["student"] = "student"


class UserUpdate(BaseModel):
    name: str
    email: EmailStr
    password: str | None = None
