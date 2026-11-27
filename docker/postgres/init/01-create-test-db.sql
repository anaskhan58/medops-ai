-- Runs once, on first start of an empty data volume.
-- A separate database for the automated test suite so tests never touch dev data.
CREATE DATABASE medops_test OWNER medops;
