-- ============================================================================
-- CareFlow Database Initialization Script
-- ============================================================================
-- This script creates the necessary database and tables for LangGraph checkpointing.
-- Run this script ONCE before starting the application.
--
-- Usage:
--   psql -U postgres -h localhost -p 5433 -f scripts/init_db.sql
--
-- Or from pgAdmin/DBeaver:
--   Execute this script in the postgres database
-- ============================================================================

-- Create database
CREATE DATABASE careflow_db
    WITH 
    OWNER = postgres
    ENCODING = 'UTF8'
    LC_COLLATE = 'en_US.UTF-8'
    LC_CTYPE = 'en_US.UTF-8'
    TABLESPACE = pg_default
    CONNECTION LIMIT = -1;

COMMENT ON DATABASE careflow_db
    IS 'CareFlow Agentic Orchestrator - State persistence for LangGraph workflows';

-- Connect to the new database
\c careflow_db

-- LangGraph will automatically create these tables when first accessed:
-- - checkpoints: Stores workflow state snapshots
-- - checkpoint_writes: Stores individual state updates
-- - checkpoint_blobs: Stores large binary data

-- You can verify tables were created after first server start:
-- SELECT tablename FROM pg_tables WHERE schemaname = 'public';

COMMENT ON SCHEMA public
    IS 'LangGraph checkpoint tables will be created here automatically';
