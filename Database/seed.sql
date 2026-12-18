-- Dummy data for the kerdoiv database
-- Runs after schema.sql (name it 02_seed.sql inside the container)
-- Questionnaires are not seeded here: the backend loads them from
-- Backend/base_questionnaires.json on every startup.

-- API keys ------------------------------------------------------------
INSERT INTO api_keys (name, key_hash, active) VALUES
    ('test-client',   'dummyhash123', true),
    ('unity-client',  'dummyhash456', true),
    ('old-client',    'dummyhash789', false);