
# ============================================================
# PART 1: IMPORTS
# ============================================================

import os

from dotenv import load_dotenv

from sqlalchemy import (
    create_engine,
    text,
    Column,
    String,
    Integer,
    func
)

from sqlalchemy.orm import (
    DeclarativeBase,
    sessionmaker,
    Session
)

from sqlalchemy.exc import IntegrityError

from pydantic import (
    BaseModel,
    Field,
    EmailStr,
    field_validator,
    computed_field,
    ConfigDict
)

from fastapi import (
    FastAPI,
    Path,
    Depends,
    Query,
    HTTPException
)

from fastapi.middleware.cors import CORSMiddleware


# ============================================================
# PART 2: LOAD DATABASE_URL FROM .env FILE
# ============================================================

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


# ============================================================
# PART 3: CREATE DATABASE ENGINE
# ============================================================

engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    version = conn.execute(text("SELECT version()")).scalar()
    print(f"Connected to {version.split(",")[0]}")


# ============================================================
# PART 4: CREATE SESSIONLOCAL AND BASE
# ============================================================

SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


# ============================================================
# PART 5: CREATE STUDENT DATABASE TABLE
# ============================================================

class StudentDB(Base):

    __tablename__ = "student_records"

    id = Column(String, primary_key=True)
    name = Column(String(50), nullable=False)
    age = Column(Integer, nullable=False)
    course = Column(String(50), nullable=False)
    marks = Column(Integer, nullable=False)
    email = Column(String, unique=True, nullable=False)


# Create the table in PostgreSQL
Base.metadata.create_all(bind=engine)

print("Table ready...")


# ============================================================
# PART 6: PYDANTIC SCHEMAS FOR INPUT
# StudentCreate and StudentUpdate
# ============================================================

class StudentCreate(BaseModel):

    id: str = Field(..., examples=["S001"])
    name: str = Field(..., min_length=2, max_length=50)
    age: int = Field(..., gt=0, le=100)
    email: EmailStr
    course: str = Field(..., max_length=50)
    marks: int = Field(..., ge=0, le=100)

    @field_validator("name")
    @classmethod
    def check_name(cls, value):
        if not value.replace(" ", "").isalpha():
            raise ValueError("Name must contain only letters and spaces")
        
        return value.title()


class StudentUpdate(BaseModel):

    name: str | None = Field(None, min_length=2, max_length=50)
    age: int | None = Field(None, gt=0, le=100)
    course: str | None = Field(None, max_length=50)
    marks: int | None = Field(None, ge=0, le=100)
    email: EmailStr | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, value):

        if not value.replace(" ", "").isalpha():
            raise ValueError("Name must contain only letters and spaces")

        return value.title()


# ============================================================
# PART 7: PYDANTIC SCHEMAS FOR OUTPUT
# StudentResponse
# ============================================================

# from_attributes=True lets Pydantic read student.marks
# (an object), not only student["marks"]

class StudentResponse(StudentCreate):
    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def grade(self) -> str:

        if self.marks >= 90:
            return "A+"

        elif self.marks >= 80:
            return "A"

        elif self.marks >= 70:
            return "B"

        elif self.marks >= 60:
            return "C"

        else:
            return "F"


# ============================================================
# PART 8: GET_DB() - ONE SESSION PER REQUEST
# ============================================================

# Opens a session, gives it to the endpoint, always closes it.
# Replaces load_data/save_data.

def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# ============================================================
# PART 9: CREATE FASTAPI APPLICATION
# ============================================================

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# PART 10: GET ONE STUDENT
# GET /student/{student_id}
# ============================================================

# Depends(get_db) means:
# Before running this endpoint, run get_db()
# and give me the database session.

@app.get(
    "/student/{student_id}",
    response_model=StudentResponse,
    tags=["GET ROUTE"]
)
def get_student(
    student_id: str = Path(..., description="The Id of the student"),
    db: Session = Depends(get_db)
):

    student = db.get(StudentDB, student_id)
    # SELECT ... WHERE id="S001"

    if student is None:

        raise HTTPException(
            status_code=404,
            detail=f"Student with the Id '{student_id}' not found"
        )

    return student


# ============================================================
# PART 11: POST - CREATE A STUDENT
# POST /CreateStudent
# ============================================================

@app.post( "/CreateStudent", response_model=StudentResponse, status_code=201, tags=["POST ROUTES"] )
def create_student(
    student: StudentCreate,
    db: Session = Depends(get_db)
):

    if db.get(StudentDB, student.id):

        raise HTTPException(
            status_code=400,
            detail=f"Student with the Id '{student.id}' already exists"
        )

    new_student = StudentDB(**student.model_dump())

    db.add(new_student)

    try:
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=400,
            detail=f"Email '{student.email}' is already used by another student"
        )

    db.refresh(new_student)

    return new_student


# ============================================================
# PART 12: PUT - UPDATE A STUDENT
# PUT /UpdateStudent/{student_id}
# ============================================================

@app.put(
    "/UpdateStudent/{student_id}",
    tags=["PUT ROUTES"]
)
def update_student(
    student_update: StudentUpdate,
    student_id: str = Path(..., description="The Id of the student"),
    db: Session = Depends(get_db)
):

    student = db.get(StudentDB, student_id)

    if student is None:

        raise HTTPException(
            status_code=404,
            detail=f"Student with the Id '{student_id}' does not exists.."
        )

    changes = student_update.model_dump(exclude_unset=True)
    # Only fields sent by the user are updated.

    for key, value in changes.items():

        setattr(student, key, value)

    try:
        db.commit()

    except IntegrityError:

        db.rollback()

        raise HTTPException(
            status_code=400,
            detail=f"Email '{student.email}' is already used by another student"
        )

    db.refresh(student)

    return student


# ============================================================
# PART 13: DELETE - REMOVE A STUDENT
# DELETE /DeleteStudent/{student_id}
# ============================================================

@app.delete(
    "/DeleteStudent/{student_id}",
    tags=["DELETE ROUTE"]
)
def DeleteStudent(
    student_id: str = Path(..., description="The Id of the student"),
    db: Session = Depends(get_db)
):

    student = db.get(StudentDB, student_id)

    if student is None:

        raise HTTPException(
            status_code=404,
            detail=f"Student with the Id '{student_id}' not found"
        )

    db.delete(student)

    db.commit()

    return {
        "message": f"Student '{student_id}' deleted successfully"
    }


# ============================================================
# PART 14: GET ALL STUDENTS
# FILTER + SORT + PAGINATION
# GET /students
# ============================================================

SORT_FIELDS = ["marks", "age", "name"]
SORT_ORDER = ["asc", "desc"]


@app.get(
    "/students",
    tags=["GET ROUTE"]
)
def get_all(

    course: str | None = Query(
        None,
        description="show only students in this course",
        examples=["Python"]
    ),

    sort_by: str | None = Query(
        None,
        description="Sort by marks, age or name"
    ),

    order: str = Query(
        "asc",
        description="asc or desc",
        examples=["desc"]
    ),

    page: int = Query(
        1,
        ge=1,
        description="Which page you want (start from 1)"
    ),

    limit: int = Query(
        2,
        ge=1,
        le=100,
        description="How many students on one page (1 to 100)"
    ),

    db: Session = Depends(get_db)

):

    # Validate sort_by
    if sort_by is not None and sort_by not in SORT_FIELDS:

        raise HTTPException(
            status_code=400,
            detail=f"Invalid sort_by '{sort_by}', Choose from {SORT_FIELDS}"
        )

    # Validate order
    if order not in SORT_ORDER:

        raise HTTPException(
            status_code=400,
            detail=f"Invalid order '{order}', Choose from {SORT_ORDER}"
        )

    # Create database query
    query = db.query(StudentDB)
    # SELECT * FROM student_records

    # Filter by course
    if course:

        query = query.filter(
            func.lower(StudentDB.course) == course.lower()
        )

    # Count total students before pagination
    total_students = query.count()

    # Sorting
    if sort_by:

        column = getattr(StudentDB, sort_by)
        # "marks" -> StudentDB.marks

        if order == "desc":

            query = query.order_by(column.desc())

        else:

            query = query.order_by(column.asc())

    else:

        query = query.order_by(StudentDB.id)
        # Fixed order, so pages never repeat a student

    # Pagination
    start = (page - 1) * limit
    # page=2, limit=2 -> start=2

    students = query.offset(start).limit(limit).all()

    # Return response
    return {

        "page": page,
        "limit": limit,
        "total_students": total_students,
        "students": students

    }
