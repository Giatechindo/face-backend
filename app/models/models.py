import uuid
from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, Float, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.base import Base


def generate_uuid():
    """Generate a new UUID"""
    return str(uuid.uuid4())


class Employee(Base):
    __tablename__ = "employees"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    employee_id = Column(String(50), unique=True, index=True, nullable=False)  # Human-readable ID like EMP001
    full_name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True)
    department = Column(String(100))
    position = Column(String(100))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    
    # Relationships
    face_encodings = relationship("FaceEncoding", back_populates="employee", cascade="all, delete-orphan")
    attendances = relationship("Attendance", back_populates="employee", cascade="all, delete-orphan")


class FaceEncoding(Base):
    __tablename__ = "face_encodings"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    employee_id = Column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    
    # Store embedding as JSON string
    embedding = Column(Text, nullable=False)  # JSON string of face embedding vector
    image_path = Column(String(255), nullable=False)  # Path to stored face image
    
    # Metadata
    model_name = Column(String(50), default="Facenet512")
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationship
    employee = relationship("Employee", back_populates="face_encodings")


class Attendance(Base):
    __tablename__ = "attendances"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    employee_id = Column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    
    # Time tracking
    clock_in = Column(DateTime(timezone=True), nullable=False)
    clock_out = Column(DateTime(timezone=True), nullable=True)
    
    # Location data
    clock_in_lat = Column(Float, nullable=True)
    clock_in_lon = Column(Float, nullable=True)
    clock_out_lat = Column(Float, nullable=True)
    clock_out_lon = Column(Float, nullable=True)
    
    # Verification
    clock_in_confidence = Column(Float, nullable=True)  # Face match confidence
    clock_out_confidence = Column(Float, nullable=True)
    clock_in_image = Column(String(255), nullable=True)  # Path to verification image
    clock_out_image = Column(String(255), nullable=True)
    
    # Status
    is_late = Column(Boolean, default=False)
    notes = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Relationship
    employee = relationship("Employee", back_populates="attendances")

