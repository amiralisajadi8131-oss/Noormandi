-- Run as a MySQL administrator. Replace the password before executing.
CREATE DATABASE IF NOT EXISTS sarv_system CHARACTER SET utf8mb4 COLLATE utf8mb4_persian_ci;
CREATE USER IF NOT EXISTS 'sarv'@'localhost' IDENTIFIED BY 'CHANGE_THIS_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, ALTER, REFERENCES
  ON sarv_system.* TO 'sarv'@'localhost';
FLUSH PRIVILEGES;
-- Then set DATABASE_URL in .env and run: python scripts/export_schema.py
-- Import the resulting docs/schema.mysql.sql into sarv_system, or let create_app create the initial schema.
