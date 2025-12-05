import os
import io
import csv
import uuid
from datetime import datetime, date, time, timedelta
from enum import Enum
from typing import Optional, List

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    status,
    UploadFile,
    File,
    Form,
    Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import FileResponse, StreamingResponse
from jose import JWTError, jwt
from pydantic import BaseModel

from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Text,
)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, Session


origins = [
    # 1. API 서버 자체 주소
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    
    # 2. **프론트엔드 (index.html)가 실행되는 주소**를 정확하게 추가
    # VS Code Live Server를 쓰는 경우 기본 포트는 5500입니다.
    "http://127.0.0.1:5500", 
    "http://localhost:5500",
    
    # 3. 로컬 파일 (file://)로 index.html을 열었을 경우
    "null",
]


# =========================
# DB 설정 (SQLite 파일: attendance.db)
# =========================
SQLALCHEMY_DATABASE_URL = "sqlite:///./attendance.db"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# 폴더 자동 생성
UPLOAD_DIR = "uploads/drawings"
ISSUE_UPLOAD_DIR = "uploads/issues"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(ISSUE_UPLOAD_DIR, exist_ok=True)


# =========================
# Enum 정의
# =========================
class Role(str, Enum):
    worker = "worker"    
    manager = "manager"  


class Gender(str, Enum):
    male = "남"
    female = "여"
    other = "기타"


# =========================
# SQLAlchemy 테이블 정의
# =========================
class SiteTable(Base):
    __tablename__ = "sites"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(Text, nullable=True)
    location = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    users = relationship("UserTable", back_populates="site")

class UserTable(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password = Column(String, nullable=False)
    full_name = Column(String)
    birth_date = Column(Date)
    gender = Column(String)
    role = Column(String, nullable=False)
    trade_type = Column(String)
    phone = Column(String)
    email = Column(String)
    disabled = Column(Boolean, default=False)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=False)
    attendances = relationship("AttendanceTable", back_populates="user")
    site = relationship("SiteTable", back_populates="users")

class AttendanceTable(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(Date, index=True)
    check_in_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)
    check_in_status = Column(String, nullable=True)
    check_out_status = Column(String, nullable=True)
    user = relationship("UserTable", back_populates="attendances")

class NoticeTable(Base):
    __tablename__ = "notices"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    writer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    writer = relationship("UserTable")

class EmergencyAlertTable(Base):
    __tablename__ = "emergency_alerts"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    message = Column(Text, nullable=False)
    location_text = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_resolved = Column(Boolean, default=False)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    
    user = relationship("UserTable", foreign_keys=[user_id])
    resolved_by = relationship("UserTable", foreign_keys=[resolved_by_id])

class IssueReportTable(Base):
    __tablename__ = "issue_reports"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    issue_type = Column(String, nullable=True)
    status = Column(String, default="등록됨")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    image_path = Column(String, nullable=True)
    image_original_name = Column(String, nullable=True)
    user = relationship("UserTable")

class DrawingTable(Base):
    __tablename__ = "drawings"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    file_path = Column(String, nullable=False)
    original_filename = Column(String, nullable=False)
    content_type = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    uploader = relationship("UserTable")

class ProcessTaskTable(Base):
    __tablename__ = "process_tasks"
    id = Column(Integer, primary_key=True, index=True)
    location = Column(String, nullable=False)
    work_name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    status = Column(String, default="계획")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_by = relationship("UserTable")

Base.metadata.create_all(bind=engine)


# =========================
# Pydantic 모델
# =========================
class Token(BaseModel):
    access_token: str
    token_type: str

class SiteBase(BaseModel):
    name: str
    description: Optional[str] = None
    location: Optional[str] = None

class SiteCreate(SiteBase):
    pass

class SiteRead(SiteBase):
    id: int
    is_active: bool
    created_at: datetime

class User(BaseModel):
    id: Optional[int] = None
    username: str
    full_name: Optional[str] = None
    birth_date: Optional[date] = None
    gender: Optional[Gender] = None
    role: Role
    trade_type: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    disabled: Optional[bool] = False
    site_id: int

class UserInDB(User):
    password: str

class SignupUser(BaseModel):
    username: str
    password: str
    full_name: str
    birth_date: date
    gender: Gender
    role: Role
    trade_type: str
    phone: str
    email: str
    site_id: Optional[int] = None            
    site_name: Optional[str] = None          
    site_description: Optional[str] = None
    site_location: Optional[str] = None

class UpdateUser(BaseModel):
    full_name: Optional[str] = None
    birth_date: Optional[date] = None
    gender: Optional[Gender] = None
    trade_type: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None

class AttendanceRecord(BaseModel):
    id: Optional[int] = None
    date: date
    username: str
    full_name: Optional[str] = None
    role: Role
    check_in_time: Optional[datetime] = None
    check_out_time: Optional[datetime] = None
    check_in_status: Optional[str] = None
    check_out_status: Optional[str] = None

class NoticeBase(BaseModel):
    title: str
    content: str

class NoticeCreate(NoticeBase):
    pass

class NoticeUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None

class NoticeRead(NoticeBase):
    id: int
    created_at: datetime
    updated_at: datetime
    writer_username: str
    writer_full_name: Optional[str] = None

class EmergencyAlertBase(BaseModel):
    message: str
    location_text: Optional[str] = None

class EmergencyAlertCreate(EmergencyAlertBase):
    pass

class EmergencyAlertRead(EmergencyAlertBase):
    id: int
    user_id: int
    username: str
    full_name: Optional[str] = None
    created_at: datetime
    is_resolved: bool
    resolved_at: Optional[datetime] = None
    resolved_by_username: Optional[str] = None
    resolved_by_full_name: Optional[str] = None

class IssueBase(BaseModel):
    title: str
    description: str
    issue_type: Optional[str] = None

class IssueCreate(IssueBase):
    pass

class IssueUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    issue_type: Optional[str] = None
    status: Optional[str] = None 

class IssueRead(IssueBase):
    id: int
    username: str
    full_name: Optional[str] = None
    status: str
    created_at: datetime
    updated_at: datetime
    image_url: Optional[str] = None

class DrawingBase(BaseModel):
    title: str
    description: Optional[str] = None

class DrawingRead(DrawingBase):
    id: int
    original_filename: str
    content_type: Optional[str] = None
    created_at: datetime
    uploader_username: str
    uploader_full_name: Optional[str] = None

class ProcessBase(BaseModel):
    location: str
    work_name: str
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[str] = "계획"

class ProcessCreate(ProcessBase):
    pass

class ProcessUpdate(BaseModel):
    location: Optional[str] = None
    work_name: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    status: Optional[str] = None

class ProcessRead(ProcessBase):
    id: int
    created_at: datetime
    updated_at: datetime
    created_by_username: str
    created_by_full_name: Optional[str] = None


# =========================
# 앱 설정
# =========================
SECRET_KEY = "YOUR_SUPER_SECRET_KEY"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
WORK_START_TIME = time(7, 50)
WORK_END_TIME = time(16, 30)

app = FastAPI(title="건설 현장 통합 관리 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


# =========================
# 의존성 및 유틸
# =========================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def site_row_to_schema(row: SiteTable) -> SiteRead:
    return SiteRead(
        id=row.id, name=row.name, description=row.description,
        location=row.location, is_active=row.is_active, created_at=row.created_at
    )

def get_user_by_username(db: Session, username: str) -> Optional[UserInDB]:
    row = db.query(UserTable).filter(UserTable.username == username).first()
    if not row: return None
    gender = Gender(row.gender) if row.gender else None
    role = Role(row.role)
    return UserInDB(
        id=row.id, username=row.username, full_name=row.full_name,
        birth_date=row.birth_date, gender=gender, role=role,
        trade_type=row.trade_type, phone=row.phone, email=row.email,
        disabled=row.disabled, site_id=row.site_id, password=row.password
    )

def authenticate_user(db: Session, username: str, password: str) -> Optional[UserInDB]:
    user = get_user_by_username(db, username)
    if not user or password != user.password: return None
    return user

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_today_attendance(db: Session, user_id: int) -> AttendanceTable:
    today = date.today()
    row = db.query(AttendanceTable).filter(AttendanceTable.user_id == user_id, AttendanceTable.date == today).first()
    if row: return row
    row = AttendanceTable(user_id=user_id, date=today)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row

def attendance_row_to_schema(row: AttendanceTable) -> AttendanceRecord:
    return AttendanceRecord(
        id=row.id, date=row.date, username=row.user.username, full_name=row.user.full_name,
        role=Role(row.user.role), check_in_time=row.check_in_time, check_out_time=row.check_out_time,
        check_in_status=row.check_in_status, check_out_status=row.check_out_status
    )

def notice_row_to_schema(row: NoticeTable) -> NoticeRead:
    return NoticeRead(
        id=row.id, title=row.title, content=row.content, created_at=row.created_at,
        updated_at=row.updated_at, writer_username=row.writer.username, writer_full_name=row.writer.full_name
    )

def user_row_to_schema(row: UserTable) -> User:
    gender = Gender(row.gender) if row.gender else None
    role = Role(row.role)
    return User(
        id=row.id, username=row.username, full_name=row.full_name, birth_date=row.birth_date,
        gender=gender, role=role, trade_type=row.trade_type, phone=row.phone, email=row.email,
        disabled=row.disabled, site_id=row.site_id
    )

def emergency_row_to_schema(row: EmergencyAlertTable) -> EmergencyAlertRead:
    return EmergencyAlertRead(
        id=row.id, message=row.message, location_text=row.location_text, user_id=row.user_id,
        username=row.user.username, full_name=row.user.full_name, created_at=row.created_at,
        is_resolved=row.is_resolved, resolved_at=row.resolved_at,
        resolved_by_username=row.resolved_by.username if row.resolved_by else None,
        resolved_by_full_name=row.resolved_by.full_name if row.resolved_by else None
    )

def issue_row_to_schema(row: IssueReportTable) -> IssueRead:
    image_url = f"/issues/{row.id}/file" if row.image_path else None
    return IssueRead(
        id=row.id, title=row.title, description=row.description, issue_type=row.issue_type,
        username=row.user.username if row.user else "알 수 없음",
        full_name=row.user.full_name if row.user else None,
        status=row.status, created_at=row.created_at, updated_at=row.updated_at, image_url=image_url
    )

def drawing_row_to_schema(row: DrawingTable) -> DrawingRead:
    return DrawingRead(
        id=row.id, title=row.title, description=row.description, original_filename=row.original_filename,
        content_type=row.content_type, created_at=row.created_at,
        uploader_username=row.uploader.username, uploader_full_name=row.uploader.full_name
    )

def process_row_to_schema(row: ProcessTaskTable) -> ProcessRead:
    return ProcessRead(
        id=row.id, location=row.location, work_name=row.work_name, description=row.description,
        start_date=row.start_date, end_date=row.end_date, status=row.status,
        created_at=row.created_at, updated_at=row.updated_at,
        created_by_username=row.created_by.username, created_by_full_name=row.created_by.full_name
    )

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> UserInDB:
    creds_ex = HTTPException(status_code=401, detail="인증 실패", headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None: raise creds_ex
    except JWTError: raise creds_ex
    user = get_user_by_username(db, username)
    if user is None: raise creds_ex
    if user.disabled: raise HTTPException(status_code=400, detail="비활성화된 사용자")
    return user

async def get_current_active_manager(current_user: UserInDB = Depends(get_current_user)) -> UserInDB:
    if current_user.role != Role.manager: raise HTTPException(status_code=403, detail="관리자 권한 필요")
    return current_user


# =========================
# API 라우트
# =========================

# --- 사이트 ---
@app.post("/sites", response_model=SiteRead, tags=["관리자 기능"])
async def create_site(site: SiteCreate, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    if db.query(SiteTable).filter(SiteTable.name == site.name).first():
        raise HTTPException(status_code=400, detail="이미 존재하는 현장 이름")
    row = SiteTable(name=site.name, description=site.description, location=site.location, is_active=True)
    db.add(row); db.commit(); db.refresh(row)
    return site_row_to_schema(row)

@app.get("/sites", response_model=List[SiteRead], tags=["관리자 기능"])
async def list_sites(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    rows = db.query(SiteTable).order_by(SiteTable.created_at.desc()).all()
    return [site_row_to_schema(r) for r in rows]

@app.get("/sites/{site_id}", response_model=SiteRead, tags=["관리자 기능"])
async def get_site(site_id: int, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = db.query(SiteTable).filter(SiteTable.id == site_id).first()
    if not row: raise HTTPException(status_code=404, detail="현장 없음")
    return site_row_to_schema(row)

# --- 인증 ---
@app.post("/signup", response_model=User, tags=["공용 기능"])
async def signup(user: SignupUser, db: Session = Depends(get_db)):
    if db.query(UserTable).filter(UserTable.username == user.username).first():
        raise HTTPException(status_code=400, detail="이미 존재하는 아이디")
    site_id = None
    if user.site_id:
        site = db.query(SiteTable).filter(SiteTable.id == user.site_id, SiteTable.is_active == True).first()
        if not site: raise HTTPException(status_code=400, detail="유효한 현장 아님")
        site_id = site.id
    elif user.role == Role.manager and user.site_name:
        if db.query(SiteTable).filter(SiteTable.name == user.site_name).first():
            raise HTTPException(status_code=400, detail="이미 존재하는 현장 이름")
        new_site = SiteTable(name=user.site_name, description=user.site_description, location=user.site_location, is_active=True)
        db.add(new_site); db.commit(); db.refresh(new_site)
        site_id = new_site.id
    else:
        raise HTTPException(status_code=400, detail="현장 ID 또는 새 현장 정보 필요")

    row = UserTable(
        username=user.username, password=user.password, full_name=user.full_name,
        birth_date=user.birth_date, gender=user.gender.value, role=user.role.value,
        trade_type=user.trade_type, phone=user.phone, email=user.email, disabled=False, site_id=site_id
    )
    db.add(row); db.commit(); db.refresh(row)
    return user_row_to_schema(row)

@app.post("/login", response_model=Token, tags=["공용 기능"])
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user: raise HTTPException(status_code=401, detail="로그인 실패")
    access_token = create_access_token({"sub": user.username, "role": user.role.value})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/me", response_model=User, tags=["공용 기능"])
async def read_me(current_user: UserInDB = Depends(get_current_user)):
    return current_user

@app.put("/me", response_model=User, tags=["공용 기능"])
async def update_me(update: UpdateUser, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(UserTable).filter(UserTable.id == current_user.id).first()
    if update.full_name: row.full_name = update.full_name
    if update.birth_date: row.birth_date = update.birth_date
    if update.gender: row.gender = update.gender.value
    if update.trade_type: row.trade_type = update.trade_type
    if update.phone: row.phone = update.phone
    if update.email: row.email = update.email
    if update.password: row.password = update.password
    db.add(row); db.commit(); db.refresh(row)
    return get_user_by_username(db, row.username)

# --- 출석 ---
@app.post("/attendance/check-in", response_model=AttendanceRecord, tags=["공용 기능"])
async def check_in(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now()
    row = get_today_attendance(db, current_user.id)
    if row.check_in_time: raise HTTPException(status_code=400, detail="이미 출근함")
    row.check_in_status = "정상 출근" if now.time() <= WORK_START_TIME else "지각"
    row.check_in_time = now
    db.add(row); db.commit(); db.refresh(row)
    return attendance_row_to_schema(row)

@app.post("/attendance/check-out", response_model=AttendanceRecord, tags=["공용 기능"])
async def check_out(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now()
    row = get_today_attendance(db, current_user.id)
    if not row.check_in_time: raise HTTPException(status_code=400, detail="출근 먼저 하세요")
    if row.check_out_time: raise HTTPException(status_code=400, detail="이미 퇴근함")
    row.check_out_status = "정상 퇴근" if now.time() >= WORK_END_TIME else "조퇴"
    row.check_out_time = now
    db.add(row); db.commit(); db.refresh(row)
    return attendance_row_to_schema(row)

@app.get("/attendance/me", response_model=List[AttendanceRecord], tags=["공용 기능"])
async def my_attendance(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(AttendanceTable).filter(AttendanceTable.user_id == current_user.id).order_by(AttendanceTable.date.desc()).all()
    return [attendance_row_to_schema(r) for r in rows]

# --- 관리자 기능 ---
@app.get("/manager/users", response_model=List[User], tags=["관리자 기능"])
async def manager_list_users(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    rows = db.query(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(UserTable.username).all()
    return [user_row_to_schema(r) for r in rows]

@app.get("/manager/users/{username}", response_model=User, tags=["관리자 기능"])
async def manager_get_user(username: str, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = db.query(UserTable).filter(UserTable.username == username, UserTable.site_id == current_user.site_id).first()
    if not row: raise HTTPException(status_code=404, detail="사용자 없음")
    return user_row_to_schema(row)

@app.get("/manager/attendance/all", response_model=List[AttendanceRecord], tags=["관리자 기능"])
async def manager_all_attendance(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    rows = db.query(AttendanceTable).join(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(AttendanceTable.date.desc(), UserTable.username).all()
    return [attendance_row_to_schema(r) for r in rows]

@app.get("/manager/attendance/today", response_model=List[AttendanceRecord], tags=["관리자 기능"])
async def manager_today_attendance(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    today = date.today()
    rows = db.query(AttendanceTable).join(UserTable).filter(AttendanceTable.date == today, UserTable.site_id == current_user.site_id).order_by(UserTable.username).all()
    return [attendance_row_to_schema(r) for r in rows]

@app.get("/manager/attendance/export-csv", tags=["관리자 기능"])
async def export_attendance_csv(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    query = db.query(AttendanceTable).join(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(AttendanceTable.date, UserTable.username)
    rows = query.all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["ID", "아이디", "이름", "역할", "날짜", "출근", "상태", "퇴근", "상태"])
    for r in rows:
        writer.writerow([
            r.id, r.user.username, r.user.full_name, r.user.role, r.date,
            r.check_in_time, r.check_in_status, r.check_out_time, r.check_out_status
        ])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue().encode("utf-8-sig")]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=attendance.csv"})

# --- 공지사항 ---
@app.get("/notices", response_model=List[NoticeRead], tags=["작업자 기능"])
async def list_notices(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(NoticeTable).join(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(NoticeTable.created_at.desc()).all()
    return [notice_row_to_schema(r) for r in rows]

@app.post("/manager/notices", response_model=NoticeRead, tags=["관리자 기능"])
async def create_notice(notice: NoticeCreate, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = NoticeTable(title=notice.title, content=notice.content, writer_id=current_user.id)
    db.add(row); db.commit(); db.refresh(row)
    return notice_row_to_schema(row)

@app.delete("/manager/notices/{notice_id}", tags=["관리자 기능"])
async def delete_notice(notice_id: int, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = db.query(NoticeTable).filter(NoticeTable.id == notice_id).first()
    if not row or row.writer.site_id != current_user.site_id: raise HTTPException(status_code=404)
    db.delete(row); db.commit()
    return {"detail": "삭제됨"}

# --- 비상 알림 ---
@app.post("/alerts/emergency", response_model=EmergencyAlertRead, tags=["작업자 기능"])
async def create_alert(alert: EmergencyAlertCreate, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = EmergencyAlertTable(user_id=current_user.id, message=alert.message, location_text=alert.location_text)
    db.add(row); db.commit(); db.refresh(row)
    return emergency_row_to_schema(row)

@app.get("/alerts/emergency/me", response_model=List[EmergencyAlertRead], tags=["작업자 기능"])
async def my_alerts(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(EmergencyAlertTable).filter(EmergencyAlertTable.user_id == current_user.id).order_by(EmergencyAlertTable.created_at.desc()).all()
    return [emergency_row_to_schema(r) for r in rows]

@app.get("/manager/alerts/emergency", response_model=List[EmergencyAlertRead], tags=["관리자 기능"])
async def list_alerts(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    rows = db.query(EmergencyAlertTable).join(EmergencyAlertTable.user).filter(UserTable.site_id == current_user.site_id).order_by(EmergencyAlertTable.created_at.desc()).all()
    return [emergency_row_to_schema(r) for r in rows]

@app.put("/manager/alerts/emergency/{alert_id}/resolve", response_model=EmergencyAlertRead, tags=["관리자 기능"])
async def resolve_alert(alert_id: int, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = db.query(EmergencyAlertTable).filter(EmergencyAlertTable.id == alert_id).first()
    if not row or row.user.site_id != current_user.site_id: raise HTTPException(status_code=404)
    row.is_resolved = True; row.resolved_at = datetime.utcnow(); row.resolved_by_id = current_user.id
    db.add(row); db.commit(); db.refresh(row)
    return emergency_row_to_schema(row)

# --- 하자 신고 ---
@app.post("/issues", response_model=IssueRead, tags=["작업자 기능"])
async def create_issue(
    title: str = Form(...),
    description: str = Form(...),
    issue_type: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    current_user: UserInDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image_path, image_original_name = None, None
    if photo:
        _, ext = os.path.splitext(photo.filename)
        unique_name = f"{uuid.uuid4().hex}{ext}"
        save_path = os.path.join(ISSUE_UPLOAD_DIR, unique_name)
        file_bytes = await photo.read()
        with open(save_path, "wb") as f: f.write(file_bytes)
        image_path = save_path
        image_original_name = photo.filename

    row = IssueReportTable(
        user_id=current_user.id, title=title, description=description, issue_type=issue_type,
        status="등록됨", image_path=image_path, image_original_name=image_original_name
    )
    db.add(row); db.commit(); db.refresh(row)
    return issue_row_to_schema(row)

@app.get("/issues/{issue_id}/file", tags=["작업자 기능"])
async def get_issue_file(issue_id: int, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(IssueReportTable).filter(IssueReportTable.id == issue_id).first()
    if not row or row.user.site_id != current_user.site_id: raise HTTPException(status_code=404)
    if not row.image_path or not os.path.exists(row.image_path): return Response(status_code=204)
    return FileResponse(row.image_path, filename=row.image_original_name)

@app.get("/issues/me", response_model=List[IssueRead], tags=["작업자 기능"])
async def my_issues(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(IssueReportTable).filter(IssueReportTable.user_id == current_user.id).order_by(IssueReportTable.created_at.desc()).all()
    return [issue_row_to_schema(r) for r in rows]

@app.get("/manager/issues", response_model=List[IssueRead], tags=["관리자 기능"])
async def manager_issues(current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    rows = db.query(IssueReportTable).join(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(IssueReportTable.created_at.desc()).all()
    return [issue_row_to_schema(r) for r in rows]

# 🔥 [이 부분이 404 원인이었음. 확실히 추가함]
@app.patch("/manager/issues/{issue_id}/resolve", response_model=IssueRead, tags=["관리자 기능"])
async def resolve_issue(issue_id: int, current_user: UserInDB = Depends(get_current_active_manager), db: Session = Depends(get_db)):
    row = db.query(IssueReportTable).filter(IssueReportTable.id == issue_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="해당 하자를 찾을 수 없습니다.")
    
    # 다른 현장의 하자글을 수정하려는지 체크
    if row.user.site_id != current_user.site_id:
         raise HTTPException(status_code=404, detail="권한이 없거나 해당 현장의 하자가 아닙니다.")

    row.status = "해결됨"
    row.updated_at = datetime.utcnow()
    db.add(row); db.commit(); db.refresh(row)
    return issue_row_to_schema(row)

# =========================
# 도면 업로드 / 조회 / 다운로드
# =========================
@app.post(
    "/manager/drawings",
    response_model=DrawingRead,
    tags=["관리자 기능"],
)
async def upload_drawing(
    title: str = Form(...),
    description: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: UserInDB = Depends(get_current_active_manager),
    db: Session = Depends(get_db),
):
    """
    ▶ 도면 파일 업로드 (관리자 전용, 내 현장)

    - PDF, 이미지 등 도면 파일을 서버에 업로드하고
      작업자들이 /drawings API로 조회하여 볼 수 있음
    """
    _, ext = os.path.splitext(file.filename)
    unique_name = f"{uuid.uuid4().hex}{ext}"
    save_path = os.path.join(UPLOAD_DIR, unique_name)

    file_bytes = await file.read()
    with open(save_path, "wb") as f:
        f.write(file_bytes)

    row = DrawingTable(
        title=title,
        description=description,
        file_path=save_path,
        original_filename=file.filename,
        content_type=file.content_type,
        uploader_id=current_user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return drawing_row_to_schema(row)

@app.get("/drawings/file/{file_id}")
async def download_drawing(file_id: int, db: Session = Depends(get_db), current_user: UserInDB = Depends(get_current_user)):
    file = db.query(DrawingTable).filter(DrawingTable.id == file_id).first()

    if not file or file.site_id != current_user.site_id:
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")

    if not os.path.exists(file.file_path):
        raise HTTPException(status_code=404, detail="저장된 파일이 존재하지 않습니다.")

    return FileResponse(
        file.file_path,
        filename=file.original_name,
        media_type="application/octet-stream"
    )

@app.get(
    "/drawings",
    response_model=List[DrawingRead],
    tags=["작업자 기능"],
)
async def list_drawings(
    current_user: UserInDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    ▶ 도면 목록 조회 (작업자/관리자 공용)

    - 내 현장의 관리자들이 업로드한 도면 리스트 확인
    """
    rows = (
        db.query(DrawingTable)
        .join(UserTable, DrawingTable.uploader_id == UserTable.id)
        .filter(UserTable.site_id == current_user.site_id)
        .order_by(DrawingTable.created_at.desc())
        .all()
    )
    return [drawing_row_to_schema(r) for r in rows]


@app.get(
    "/drawings/{drawing_id}",
    response_model=DrawingRead,
    tags=["작업자 기능"],
)
async def get_drawing(
    drawing_id: int,
    current_user: UserInDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    ▶ 특정 도면 메타데이터 조회 (제목, 설명, 업로더 정보 등)
    """
    row = (
        db.query(DrawingTable)
        .join(UserTable, DrawingTable.uploader_id == UserTable.id)
        .filter(DrawingTable.id == drawing_id)
        .first()
    )
    if not row or row.uploader.site_id != current_user.site_id:
        raise HTTPException(status_code=404, detail="도면을 찾을 수 없습니다.")
    return drawing_row_to_schema(row)


@app.get(
    "/drawings/{drawing_id}/file",
    tags=["작업자 기능"],
)
async def download_drawing_file(
    drawing_id: int,
    current_user: UserInDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    ▶ 도면 파일 다운로드 (작업자/관리자 공용)

    - 브라우저에서 바로 열리거나, 파일로 저장됨
    """
    row = db.query(DrawingTable).filter(DrawingTable.id == drawing_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="도면을 찾을 수 없습니다.")
    if row.uploader.site_id != current_user.site_id:
        raise HTTPException(status_code=404, detail="도면을 찾을 수 없습니다.")

    if not os.path.exists(row.file_path):
        raise HTTPException(status_code=500, detail="서버에 도면 파일이 존재하지 않습니다.")

    return FileResponse(
        row.file_path,
        media_type=row.content_type or "application/octet-stream",
        filename=row.original_filename,
    )


@app.delete(
    "/manager/drawings/{drawing_id}",
    tags=["관리자 기능"],
)
async def delete_drawing(
    drawing_id: int,
    current_user: UserInDB = Depends(get_current_active_manager),
    db: Session = Depends(get_db),
):
    """
    ▶ 도면 삭제 (파일 + DB 레코드, 관리자 전용, 같은 현장)
    """
    row = db.query(DrawingTable).filter(DrawingTable.id == drawing_id).first()
    if not row or row.uploader.site_id != current_user.site_id:
        raise HTTPException(status_code=404, detail="도면을 찾을 수 없습니다.")

    if os.path.exists(row.file_path):
        try:
            os.remove(row.file_path)
        except Exception:
            pass

    db.delete(row)
    db.commit()
    return {"detail": "도면이 삭제되었습니다."}

# --- 공정 관리 ---
@app.post("/processes", response_model=ProcessRead, tags=["작업자 기능"])
async def create_process(process: ProcessCreate, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = ProcessTaskTable(
        location=process.location, work_name=process.work_name, description=process.description,
        start_date=process.start_date, end_date=process.end_date, status=process.status or "계획", created_by_id=current_user.id
    )
    db.add(row); db.commit(); db.refresh(row)
    return process_row_to_schema(row)

@app.get("/processes", response_model=List[ProcessRead], tags=["작업자 기능"])
async def list_processes(current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ProcessTaskTable).join(UserTable).filter(UserTable.site_id == current_user.site_id).order_by(ProcessTaskTable.start_date, ProcessTaskTable.location).all()
    return [process_row_to_schema(r) for r in rows]

@app.patch("/processes/{process_id}", response_model=ProcessRead, tags=["작업자 기능"])
async def update_process(process_id: int, process_update: ProcessUpdate, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(ProcessTaskTable).filter(ProcessTaskTable.id == process_id).first()
    if not row or row.created_by.site_id != current_user.site_id: raise HTTPException(status_code=404, detail="공정 없음")
    if current_user.role != Role.manager and row.created_by_id != current_user.id: raise HTTPException(status_code=403, detail="권한 없음")
    
    if process_update.status: row.status = process_update.status
    if process_update.location: row.location = process_update.location
    if process_update.work_name: row.work_name = process_update.work_name
    if process_update.description: row.description = process_update.description
    
    db.add(row); db.commit(); db.refresh(row)
    return process_row_to_schema(row)

@app.delete("/processes/{process_id}", tags=["작업자 기능"])
async def delete_process(process_id: int, current_user: UserInDB = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.query(ProcessTaskTable).filter(ProcessTaskTable.id == process_id).first()
    if not row or row.created_by.site_id != current_user.site_id: raise HTTPException(status_code=404)
    if current_user.role != Role.manager and row.created_by_id != current_user.id: raise HTTPException(status_code=403)
    db.delete(row); db.commit()
    return {"detail": "삭제됨"}

# --- 퍼블릭 ---
@app.get("/public/sites", response_model=List[SiteRead])
async def public_sites(db: Session = Depends(get_db)):
    rows = db.query(SiteTable).filter(SiteTable.is_active == True).all()
    return [site_row_to_schema(r) for r in rows]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

@app.get("/drawings/{drawing_id}/file", tags=["도면"])
async def download_drawing(drawing_id: int, db: Session = Depends(get_db)):
    row = db.query(DrawingTable).filter(DrawingTable.id == drawing_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="도면 없음")

    if not os.path.exists(row.file_path):
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없음")

    return FileResponse(
        row.file_path,
        media_type=row.content_type or "application/octet-stream",
        filename=row.original_filename
    )
