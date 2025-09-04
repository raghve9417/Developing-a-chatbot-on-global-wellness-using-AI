from pydantic import BaseModel, EmailStr, Field
from typing import Optional

class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    full_name: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

class ProfileUpdate(BaseModel):
    age_group: Optional[str] = None
    language: Optional[str] = None
    wellness_goals: Optional[str] = None

class ProfileOut(ProfileUpdate):
    email: EmailStr
    full_name: Optional[str] = None
