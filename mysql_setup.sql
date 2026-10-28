-- Run in MySQL Workbench as a MySQL administrator. Change the example password.
CREATE DATABASE IF NOT EXISTS nexora_cms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'nexora'@'localhost' IDENTIFIED BY 'CHANGE_ME';
GRANT ALL PRIVILEGES ON nexora_cms.* TO 'nexora'@'localhost';
