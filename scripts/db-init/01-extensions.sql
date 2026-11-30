-- Runs once when the Postgres volume is first created.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE DATABASE styleiq_test;
\c styleiq_test
CREATE EXTENSION IF NOT EXISTS vector;
