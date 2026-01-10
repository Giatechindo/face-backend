"""
Database setup and seeder script.
Run this to create tables and seed demo data.

Usage:
    python scripts/setup_db.py
"""
import asyncio
import sys
from pathlib import Path

# Add the app directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from app.db.base import engine, Base, async_session_maker
from app.models.models import Employee, FaceEncoding, Attendance


async def create_tables():
    """Create all database tables."""
    print("🔧 Creating database tables...")
    
    async with engine.begin() as conn:
        # Drop all tables first (for fresh start)
        await conn.run_sync(Base.metadata.drop_all)
        # Create all tables
        await conn.run_sync(Base.metadata.create_all)
    
    print("✅ Tables created successfully!")


async def seed_demo_employees():
    """Seed demo employees (without face data - faces must be registered via API)."""
    print("🌱 Seeding demo employees...")
    
    demo_employees = [
        {
            "employee_id": "EMP001",
            "full_name": "John Doe",
            "email": "john.doe@company.com",
            "department": "Engineering",
            "position": "Software Developer",
        },
        {
            "employee_id": "EMP002",
            "full_name": "Jane Smith",
            "email": "jane.smith@company.com",
            "department": "Engineering",
            "position": "Senior Developer",
        },
        {
            "employee_id": "EMP003",
            "full_name": "Bob Johnson",
            "email": "bob.johnson@company.com",
            "department": "HR",
            "position": "HR Manager",
        },
        {
            "employee_id": "EMP004",
            "full_name": "Alice Williams",
            "email": "alice.williams@company.com",
            "department": "Design",
            "position": "UI/UX Designer",
        },
        {
            "employee_id": "EMP005",
            "full_name": "Charlie Brown",
            "email": "charlie.brown@company.com",
            "department": "Marketing",
            "position": "Marketing Specialist",
        },
    ]
    
    async with async_session_maker() as session:
        for emp_data in demo_employees:
            employee = Employee(**emp_data)
            session.add(employee)
        
        await session.commit()
    
    print(f"✅ Created {len(demo_employees)} demo employees!")
    print("\n📝 Demo Employees:")
    for emp in demo_employees:
        print(f"   - {emp['employee_id']}: {emp['full_name']} ({emp['department']})")


async def main():
    print("\n" + "="*50)
    print("🔐 FaceLock Attendance - Database Setup")
    print("="*50 + "\n")
    
    try:
        # Create tables
        await create_tables()
        
        # Seed demo data
        await seed_demo_employees()
        
        print("\n" + "="*50)
        print("✅ Database setup complete!")
        print("="*50)
        print("\n📌 Next Steps:")
        print("   1. Start the API server: uvicorn app.main:app --reload")
        print("   2. Open API docs: http://localhost:8000/docs")
        print("   3. Register faces for employees using POST /api/v1/users/register-face")
        print("   4. Test clock-in with POST /api/v1/attendance/clock-in")
        print("\n")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
