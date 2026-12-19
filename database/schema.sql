-- WASTE2WORTH AI: MySQL Database Schema
-- Database: waste2worth_db

CREATE DATABASE IF NOT EXISTS waste2worth_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE waste2worth_db;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS impact_records;
DROP TABLE IF EXISTS exchange_requests;
DROP TABLE IF EXISTS matching_results;
DROP TABLE IF EXISTS material_requirements;
DROP TABLE IF EXISTS waste_materials;
DROP TABLE IF EXISTS industries;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('waste_generator', 'resource_seeker', 'admin') NOT NULL DEFAULT 'waste_generator',
    phone VARCHAR(30) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_users_email (email),
    INDEX idx_users_role (role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE industries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    industry_name VARCHAR(180) NOT NULL,
    industry_type VARCHAR(120) NOT NULL,
    address VARCHAR(255) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    pincode VARCHAR(16) NOT NULL,
    contact_person VARCHAR(120) NOT NULL,
    contact_email VARCHAR(160) NOT NULL,
    contact_phone VARCHAR(30) NOT NULL,
    latitude DECIMAL(9, 6) NULL,
    longitude DECIMAL(9, 6) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_industries_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE KEY uq_industries_name_city (industry_name, city),
    INDEX idx_industries_user (user_id),
    INDEX idx_industries_city_state (city, state)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE waste_materials (
    id INT AUTO_INCREMENT PRIMARY KEY,
    industry_id INT NOT NULL,
    material_name VARCHAR(180) NOT NULL,
    category VARCHAR(100) NOT NULL,
    quantity_tons DECIMAL(12, 2) NOT NULL,
    quality_grade ENUM('Grade A', 'Grade B', 'Grade C', 'Industrial Standard') NOT NULL DEFAULT 'Grade B',
    physical_form VARCHAR(80) NOT NULL,
    properties_json JSON NULL,
    properties_summary TEXT NULL,
    unit_price_inr_per_ton DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    location_city VARCHAR(100) NOT NULL,
    location_state VARCHAR(100) NOT NULL,
    pincode VARCHAR(16) NULL,
    availability_status ENUM('available', 'reserved', 'allocated', 'exhausted') NOT NULL DEFAULT 'available',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_waste_industry FOREIGN KEY (industry_id) REFERENCES industries(id) ON DELETE CASCADE,
    INDEX idx_waste_industry (industry_id),
    INDEX idx_waste_category (category),
    INDEX idx_waste_status (availability_status),
    INDEX idx_waste_location (location_state, location_city),
    INDEX idx_waste_name (material_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE material_requirements (
    id INT AUTO_INCREMENT PRIMARY KEY,
    industry_id INT NOT NULL,
    required_material VARCHAR(180) NOT NULL,
    category VARCHAR(100) NOT NULL,
    required_quantity_tons DECIMAL(12, 2) NOT NULL,
    min_quality_grade ENUM('Grade A', 'Grade B', 'Grade C', 'Industrial Standard') NOT NULL DEFAULT 'Grade B',
    preferred_form VARCHAR(80) NULL,
    desired_properties_json JSON NULL,
    max_budget_inr_per_ton DECIMAL(12, 2) NOT NULL,
    conventional_price_inr_per_ton DECIMAL(12, 2) NOT NULL,
    preferred_city VARCHAR(100) NOT NULL,
    preferred_state VARCHAR(100) NOT NULL,
    status ENUM('open', 'matched', 'fulfilled', 'closed') NOT NULL DEFAULT 'open',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_req_industry FOREIGN KEY (industry_id) REFERENCES industries(id) ON DELETE CASCADE,
    INDEX idx_req_industry (industry_id),
    INDEX idx_req_category (category),
    INDEX idx_req_status (status),
    INDEX idx_req_location (preferred_state, preferred_city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE matching_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    requirement_id INT NOT NULL,
    waste_material_id INT NOT NULL,
    compatibility_score DECIMAL(5, 2) NOT NULL,
    material_score DECIMAL(5, 2) NOT NULL,
    quality_score DECIMAL(5, 2) NOT NULL,
    quantity_score DECIMAL(5, 2) NOT NULL,
    location_score DECIMAL(5, 2) NOT NULL,
    property_score DECIMAL(5, 2) NOT NULL,
    estimated_distance_km DECIMAL(8, 2) NOT NULL,
    estimated_transport_cost_inr DECIMAL(14, 2) NOT NULL,
    estimated_net_savings_inr DECIMAL(14, 2) NOT NULL,
    estimated_savings_pct DECIMAL(5, 2) NOT NULL,
    estimated_co2e_avoided_kg DECIMAL(14, 2) NOT NULL,
    explanation TEXT NOT NULL,
    rank_position INT NOT NULL DEFAULT 1,
    generated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_match_req FOREIGN KEY (requirement_id) REFERENCES material_requirements(id) ON DELETE CASCADE,
    CONSTRAINT fk_match_waste FOREIGN KEY (waste_material_id) REFERENCES waste_materials(id) ON DELETE CASCADE,
    UNIQUE KEY uq_match_req_waste (requirement_id, waste_material_id),
    INDEX idx_match_score (compatibility_score)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE exchange_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    waste_material_id INT NOT NULL,
    requirement_id INT NULL,
    requester_industry_id INT NOT NULL,
    supplier_industry_id INT NOT NULL,
    requested_quantity_tons DECIMAL(12, 2) NOT NULL,
    transport_rate_per_ton_km DECIMAL(8, 2) NOT NULL DEFAULT 6.50,
    estimated_distance_km DECIMAL(8, 2) NOT NULL,
    estimated_transport_cost_inr DECIMAL(14, 2) NOT NULL,
    estimated_material_cost_inr DECIMAL(14, 2) NOT NULL,
    estimated_conventional_cost_inr DECIMAL(14, 2) NOT NULL,
    estimated_net_savings_inr DECIMAL(14, 2) NOT NULL,
    notes TEXT NULL,
    status ENUM('pending', 'accepted', 'in_transit', 'completed', 'rejected', 'cancelled') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    CONSTRAINT fk_exchange_waste FOREIGN KEY (waste_material_id) REFERENCES waste_materials(id) ON DELETE CASCADE,
    CONSTRAINT fk_exchange_req FOREIGN KEY (requirement_id) REFERENCES material_requirements(id) ON DELETE SET NULL,
    CONSTRAINT fk_exchange_requester FOREIGN KEY (requester_industry_id) REFERENCES industries(id) ON DELETE CASCADE,
    CONSTRAINT fk_exchange_supplier FOREIGN KEY (supplier_industry_id) REFERENCES industries(id) ON DELETE CASCADE,
    INDEX idx_exchange_status (status),
    INDEX idx_exchange_requester (requester_industry_id),
    INDEX idx_exchange_supplier (supplier_industry_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE impact_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    exchange_request_id INT NOT NULL,
    waste_material_id INT NOT NULL,
    category VARCHAR(100) NOT NULL,
    reused_quantity_tons DECIMAL(12, 2) NOT NULL,
    landfill_diversion_tons DECIMAL(12, 2) NOT NULL,
    emission_factor_kg_co2e_per_ton DECIMAL(10, 2) NOT NULL,
    co2e_saved_kg DECIMAL(14, 2) NOT NULL,
    resource_recovery_pct DECIMAL(5, 2) NOT NULL,
    cost_savings_inr DECIMAL(14, 2) NOT NULL,
    impact_status ENUM('potential', 'verified_completed') NOT NULL DEFAULT 'verified_completed',
    recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_impact_exchange FOREIGN KEY (exchange_request_id) REFERENCES exchange_requests(id) ON DELETE CASCADE,
    CONSTRAINT fk_impact_waste FOREIGN KEY (waste_material_id) REFERENCES waste_materials(id) ON DELETE CASCADE,
    UNIQUE KEY uq_impact_exchange (exchange_request_id),
    INDEX idx_impact_status (impact_status),
    INDEX idx_impact_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
