from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional

from app.db.base import get_session
from app.models.models import Employee, FaceEncoding
from app.schemas.schemas import (
    EmployeeCreate, EmployeeResponse, EmployeeList,
    FaceRegisterResponse, FaceVerifyResponse
)
from app.services.face_service import face_service

router = APIRouter()

@router.post("/", response_model=EmployeeResponse)
async def create_employee(
    employee: EmployeeCreate,
    db: AsyncSession = Depends(get_session)
):
    """Create a new employee."""
    # Check if employee_id already exists
    result = await db.execute(
        select(Employee).where(Employee.employee_id == employee.employee_id)
    )
    existing = result.scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Employee ID already exists")
    
    # Create employee
    db_employee = Employee(
        employee_id=employee.employee_id,
        full_name=employee.full_name,
        email=employee.email,
        department=employee.department,
        position=employee.position,
    )
    db.add(db_employee)
    await db.commit()
    await db.refresh(db_employee)
    
    return EmployeeResponse(
        id=db_employee.id,
        employee_id=db_employee.employee_id,
        full_name=db_employee.full_name,
        email=db_employee.email,
        department=db_employee.department,
        position=db_employee.position,
        is_active=db_employee.is_active,
        created_at=db_employee.created_at,
        has_face_registered=False,
    )

@router.get("/", response_model=EmployeeList)
async def list_employees(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_session)
):
    """List all employees."""
    result = await db.execute(
        select(Employee).offset(skip).limit(limit)
    )
    employees = result.scalars().all()
    
    # Check if each employee has registered face
    employee_responses = []
    for emp in employees:
        face_result = await db.execute(
            select(FaceEncoding).where(FaceEncoding.employee_id == emp.id).limit(1)
        )
        has_face = face_result.scalar_one_or_none() is not None
        
        employee_responses.append(EmployeeResponse(
            id=emp.id,
            employee_id=emp.employee_id,
            full_name=emp.full_name,
            email=emp.email,
            department=emp.department,
            position=emp.position,
            is_active=emp.is_active,
            created_at=emp.created_at,
            has_face_registered=has_face,
        ))
    
    # Get total count
    count_result = await db.execute(select(Employee))
    total = len(count_result.scalars().all())
    
    return EmployeeList(employees=employee_responses, total=total)

@router.get("/{employee_id}", response_model=EmployeeResponse)
async def get_employee(
    employee_id: str,
    db: AsyncSession = Depends(get_session)
):
    """Get employee by ID."""
    result = await db.execute(
        select(Employee).where(Employee.employee_id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Check face registration
    face_result = await db.execute(
        select(FaceEncoding).where(FaceEncoding.employee_id == employee.id).limit(1)
    )
    has_face = face_result.scalar_one_or_none() is not None
    
    return EmployeeResponse(
        id=employee.id,
        employee_id=employee.employee_id,
        full_name=employee.full_name,
        email=employee.email,
        department=employee.department,
        position=employee.position,
        is_active=employee.is_active,
        created_at=employee.created_at,
        has_face_registered=has_face,
    )

@router.post("/register-face", response_model=FaceRegisterResponse)
async def register_face(
    employee_id: str = Form(...),
    image: UploadFile = File(...),
    db: AsyncSession = Depends(get_session)
):
    """
    Register face for an employee.
    This extracts face embedding and stores it for future verification.
    """
    # Find employee
    result = await db.execute(
        select(Employee).where(Employee.employee_id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    # Read and save image
    image_bytes = await image.read()
    image_path = face_service.save_image(image_bytes, "faces")
    
    try:
        # Check liveness first (Anti-Spoofing)
        if not face_service.is_live_face(image_path):
            face_service.cleanup_image(image_path)
            return FaceRegisterResponse(
                success=False,
                message="Liveness check failed. Please use a real camera and ensure good lighting.",
                employee_id=employee_id,
            )

        # Detect face (is_live_face already does detection, but we need to be sure before extracting)
        if not face_service.detect_face(image_path):
            face_service.cleanup_image(image_path)
            return FaceRegisterResponse(
                success=False,
                message="No face detected in the image. Please upload a clear photo of your face.",
                employee_id=employee_id,
            )
        
        # Extract embedding
        embedding = face_service.extract_embedding(image_path)
        if embedding is None:
            face_service.cleanup_image(image_path)
            return FaceRegisterResponse(
                success=False,
                message="Failed to extract face features. Please try with a clearer image.",
                employee_id=employee_id,
            )
        
        # Check for Duplicate Face (Global check against other employees)
        all_faces_result = await db.execute(
            select(FaceEncoding, Employee)
            .join(Employee, FaceEncoding.employee_id == Employee.id)
        )
        all_registered_faces = all_faces_result.all()
        
        for fe_row, emp_row in all_registered_faces:
            # Skip checking against self (if user already has a face and adds another)
            if emp_row.id == employee.id:
                continue
                
            stored_emb = face_service.json_to_embedding(fe_row.embedding)
            # Use same verification logic
            is_match, conf = face_service.verify_embedding(embedding, stored_emb)
            
            if is_match:
                face_service.cleanup_image(image_path)
                return FaceRegisterResponse(
                    success=False,
                    message=f"This face is already registered to {emp_row.full_name} ({emp_row.employee_id}). Cannot use same face for multiple accounts.",
                    employee_id=employee_id,
                )
        
        # Store face encoding
        embedding_json = face_service.embedding_to_json(embedding)
        
        # Check if this is the first face for this employee
        existing_result = await db.execute(
            select(FaceEncoding).where(FaceEncoding.employee_id == employee.id)
        )
        is_first = existing_result.scalar_one_or_none() is None
        
        face_encoding = FaceEncoding(
            employee_id=employee.id,
            embedding=embedding_json,
            image_path=image_path,
            model_name=face_service.model,
            is_primary=is_first,
        )
        db.add(face_encoding)
        await db.commit()
        await db.refresh(face_encoding)
        
        return FaceRegisterResponse(
            success=True,
            message="Face registered successfully!",
            employee_id=employee_id,
            face_encoding_id=face_encoding.id,
        )
        
    except Exception as e:
        face_service.cleanup_image(image_path)
        raise HTTPException(status_code=500, detail=f"Registration failed: {str(e)}")

@router.post("/verify-face", response_model=FaceVerifyResponse)
async def verify_face(
    image: UploadFile = File(...),
    employee_id: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_session)
):
    """
    Verify face against registered faces.
    If employee_id is provided, verify against that specific employee.
    Otherwise, search all registered faces.
    """
    # Read and save image
    image_bytes = await image.read()
    image_path = face_service.save_image(image_bytes, "verifications")
    
    try:
        # Check liveness first (Anti-Spoofing)
        if not face_service.is_live_face(image_path):
            face_service.cleanup_image(image_path)
            return FaceVerifyResponse(
                success=False,
                verified=False,
                confidence=0.0,
                message="Liveness check failed. Possible spoof attempt detected.",
            )

        # Detect face
        if not face_service.detect_face(image_path):
            face_service.cleanup_image(image_path)
            return FaceVerifyResponse(
                success=False,
                verified=False,
                confidence=0.0,
                message="No face detected in the image.",
            )
        
        # Extract embedding from input image
        input_embedding = face_service.extract_embedding(image_path)
        if input_embedding is None:
            face_service.cleanup_image(image_path)
            return FaceVerifyResponse(
                success=False,
                verified=False,
                confidence=0.0,
                message="Failed to extract face features.",
            )
        
        # Get stored embeddings to compare against
        if employee_id:
            # Verify against specific employee
            emp_result = await db.execute(
                select(Employee).where(Employee.employee_id == employee_id)
            )
            employee = emp_result.scalar_one_or_none()
            
            if not employee:
                face_service.cleanup_image(image_path)
                raise HTTPException(status_code=404, detail="Employee not found")
            
            face_result = await db.execute(
                select(FaceEncoding).where(FaceEncoding.employee_id == employee.id)
            )
            face_encodings = face_result.scalars().all()
            
            if not face_encodings:
                face_service.cleanup_image(image_path)
                return FaceVerifyResponse(
                    success=False,
                    verified=False,
                    confidence=0.0,
                    message="No registered face for this employee.",
                )
            
            # Compare against stored embeddings
            best_confidence = 0.0
            is_match = False
            
            for fe in face_encodings:
                stored_emb = face_service.json_to_embedding(fe.embedding)
                match, conf = face_service.verify_embedding(input_embedding, stored_emb)
                if conf > best_confidence:
                    best_confidence = conf
                    is_match = match
            
            face_service.cleanup_image(image_path)
            
            return FaceVerifyResponse(
                success=True,
                verified=is_match,
                employee_id=employee_id,
                employee_name=employee.full_name,
                confidence=best_confidence,
                message="Face verified!" if is_match else "Face does not match.",
            )
        else:
            # Search all registered faces
            face_result = await db.execute(
                select(FaceEncoding, Employee)
                .join(Employee, FaceEncoding.employee_id == Employee.id)
                .where(Employee.is_active == True)
            )
            all_faces = face_result.all()
            
            if not all_faces:
                face_service.cleanup_image(image_path)
                return FaceVerifyResponse(
                    success=False,
                    verified=False,
                    confidence=0.0,
                    message="No registered faces in the system.",
                )
            
            # Find best match
            best_match_employee = None
            best_confidence = 0.0
            
            for fe, emp in all_faces:
                stored_emb = face_service.json_to_embedding(fe.embedding)
                is_match, conf = face_service.verify_embedding(input_embedding, stored_emb)
                
                if is_match and conf > best_confidence:
                    best_confidence = conf
                    best_match_employee = emp
            
            face_service.cleanup_image(image_path)
            
            if best_match_employee:
                return FaceVerifyResponse(
                    success=True,
                    verified=True,
                    employee_id=best_match_employee.employee_id,
                    employee_name=best_match_employee.full_name,
                    confidence=best_confidence,
                    message=f"Face matched with {best_match_employee.full_name}!",
                )
            else:
                return FaceVerifyResponse(
                    success=True,
                    verified=False,
                    confidence=best_confidence,
                    message="No matching face found.",
                )
                
    except HTTPException:
        raise
    except Exception as e:
        face_service.cleanup_image(image_path)
        raise HTTPException(status_code=500, detail=f"Verification failed: {str(e)}")

@router.delete("/{employee_id}", status_code=204)
async def delete_employee(
    employee_id: str,
    db: AsyncSession = Depends(get_session)
):
    """
    Delete employee and their face data.
    """
    # Get employee
    result = await db.execute(
        select(Employee).where(Employee.employee_id == employee_id)
    )
    employee = result.scalar_one_or_none()
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
        
    # Get face encodings to clean up images
    face_result = await db.execute(
        select(FaceEncoding).where(FaceEncoding.employee_id == employee.id)
    )
    faces = face_result.scalars().all()
    
    # Delete images from disk
    for face in faces:
        if face.image_path:
            face_service.cleanup_image(face.image_path)
            
    # Delete employee (Cascade delete will handle FaceEncoding and Attendance records if configured)
    # If not cascade configured in models, we should delete manually.
    # Assuming SQLAlchemy relationships handle it or we delete manually.
    
    # Let's delete faces explicitly just in case
    for face in faces:
        await db.delete(face)
        
    await db.delete(employee)
    await db.commit()
    
    return None
