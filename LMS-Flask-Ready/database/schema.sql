-- Letter Management System (LMS) MySQL Schema
CREATE DATABASE IF NOT EXISTS lms_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE lms_db;

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(20) PRIMARY KEY,
    name VARCHAR(60) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('ADMIN', 'STUDENT') NOT NULL DEFAULT 'STUDENT',
    department VARCHAR(60) NOT NULL DEFAULT '',
    register_number VARCHAR(30) NOT NULL DEFAULT '',
    phone VARCHAR(10) NOT NULL DEFAULT '',
    year VARCHAR(20) NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_reg (register_number)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS letters (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id VARCHAR(20) NOT NULL,
    letter_type VARCHAR(40) NOT NULL,
    receiver VARCHAR(60) NOT NULL,
    subject VARCHAR(150) NOT NULL,
    content TEXT NOT NULL,
    letter_date DATE NOT NULL,
    status ENUM('PENDING', 'APPROVED', 'REJECTED') NOT NULL DEFAULT 'PENDING',
    admin_remark VARCHAR(300) NOT NULL DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_letters_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    INDEX idx_letters_user_id (user_id),
    INDEX idx_letters_status (status),
    INDEX idx_letters_date (letter_date),
    INDEX idx_letters_created (created_at)
) ENGINE=InnoDB AUTO_INCREMENT=101;
