"""
Database Initialization Script for CareFlow.

This script:
1. Creates the PostgreSQL database and tables
2. Sets up LangGraph checkpoint tables (auto-created by langgraph-checkpoint-postgres)
3. Creates indexes for performance
4. Initializes sample data for testing

Run with:
    python scripts/init_db.py
"""

import os
import sys
import logging
import asyncio
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def get_connection_params():
    """Get database connection parameters from environment."""
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", 5432)),
        "user": os.getenv("DB_USER", "postgres"),
        "password": os.getenv("DB_PASSWORD", ""),
    }


def create_database():
    """Create the careflow_db database."""
    params = get_connection_params()
    
    try:
        conn = psycopg2.connect(**params, database="postgres")
        conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
        cursor = conn.cursor()
        
        db_name = os.getenv("DB_NAME", "careflow_db")
        
        # Check if database exists
        cursor.execute(f"SELECT 1 FROM pg_database WHERE datname = '{db_name}'")
        if cursor.fetchone():
            logger.info(f"✓ Database '{db_name}' already exists")
        else:
            logger.info(f"Creating database '{db_name}'...")
            cursor.execute(f"CREATE DATABASE {db_name}")
            logger.info(f"✓ Database '{db_name}' created")
        
        cursor.close()
        conn.close()
        
    except Exception as e:
        logger.error(f"✗ Failed to create database: {str(e)}")
        raise


def create_application_tables():
    """Create application-specific tables."""
    params = get_connection_params()
    params["database"] = os.getenv("DB_NAME", "careflow_db")
    
    sql = """
    -- Patients Table
    CREATE TABLE IF NOT EXISTS patients (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        full_name VARCHAR(255) NOT NULL,
        email VARCHAR(255),
        phone VARCHAR(50),
        date_of_birth DATE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    -- Consultations Table
    CREATE TABLE IF NOT EXISTS consultations (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        patient_id UUID REFERENCES patients(id) ON DELETE CASCADE,
        doctor_id VARCHAR(50) NOT NULL,
        soap_note_json JSONB NOT NULL,
        status VARCHAR(20) DEFAULT 'drafting',
        thread_id VARCHAR(255) UNIQUE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        completed_at TIMESTAMP
    );
    
    -- Execution Results (audit trail)
    CREATE TABLE IF NOT EXISTS execution_results (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        consultation_id UUID REFERENCES consultations(id) ON DELETE CASCADE,
        result_json JSONB,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    -- Create indexes
    CREATE INDEX IF NOT EXISTS idx_consultations_patient_id ON consultations(patient_id);
    CREATE INDEX IF NOT EXISTS idx_consultations_doctor_id ON consultations(doctor_id);
    CREATE INDEX IF NOT EXISTS idx_consultations_status ON consultations(status);
    CREATE INDEX IF NOT EXISTS idx_consultations_thread_id ON consultations(thread_id);
    CREATE INDEX IF NOT EXISTS idx_consultations_created_at ON consultations(created_at);
    CREATE INDEX IF NOT EXISTS idx_execution_results_consultation_id ON execution_results(consultation_id);
    """
    
    try:
        conn = psycopg2.connect(**params)
        cursor = conn.cursor()
        
        for statement in sql.split(';'):
            statement = statement.strip()
            if statement:
                logger.info(f"Executing: {statement[:60]}...")
                cursor.execute(statement)
        
        conn.commit()
        logger.info("✓ Application tables created")
        cursor.close()
        conn.close()
        
    except Exception as e:
        logger.error(f"✗ Failed to create tables: {str(e)}")
        raise


def insert_sample_data():
    """Insert sample data for testing."""
    params = get_connection_params()
    params["database"] = os.getenv("DB_NAME", "careflow_db")
    
    try:
        conn = psycopg2.connect(**params)
        cursor = conn.cursor()
        
        # Check if sample data already exists
        cursor.execute("SELECT COUNT(*) FROM patients")
        if cursor.fetchone()[0] > 0:
            logger.info("✓ Sample data already exists")
            cursor.close()
            conn.close()
            return
        
        logger.info("Inserting sample data...")
        
        # Insert sample patient
        cursor.execute("""
            INSERT INTO patients (full_name, email, phone, date_of_birth)
            VALUES (
                'Jane Doe',
                'jane.doe@example.com',
                '+1-555-123-4567',
                '1990-05-15'
            )
        """)
        
        conn.commit()
        logger.info("✓ Sample data inserted")
        cursor.close()
        conn.close()
        
    except Exception as e:
        logger.error(f"✗ Failed to insert sample data: {str(e)}")
        raise


def main():
    """Main initialization flow."""
    logger.info("=" * 80)
    logger.info("CareFlow Database Initialization")
    logger.info("=" * 80)
    
    try:
        # Load environment
        from dotenv import load_dotenv
        load_dotenv()
        
        # Create database
        logger.info("\n[1/3] Creating database...")
        create_database()
        
        # Create tables
        logger.info("\n[2/3] Creating tables...")
        create_application_tables()
        
        # Insert sample data
        logger.info("\n[3/3] Inserting sample data...")
        insert_sample_data()
        
        logger.info("\n" + "=" * 80)
        logger.info("✓ Database initialization complete!")
        logger.info("=" * 80)
        logger.info("\nNext steps:")
        logger.info("1. Update .env with database credentials")
        logger.info("2. Run: uvicorn main:app --reload")
        logger.info("3. Navigate to: http://localhost:9000/docs")
        
    except Exception as e:
        logger.error(f"\n✗ Initialization failed: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
