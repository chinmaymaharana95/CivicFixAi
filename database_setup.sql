-- Run this script in MySQL Workbench or MySQL command line as a MySQL administrator.
CREATE DATABASE IF NOT EXISTS civicfix_ai
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'civicfix_user'@'localhost'
IDENTIFIED BY 'CivicFixDb2026Safe';

GRANT ALL PRIVILEGES ON civicfix_ai.* TO 'civicfix_user'@'localhost';
FLUSH PRIVILEGES;

-- Flask-SQLAlchemy creates the application tables automatically on first run.
