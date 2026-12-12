-- Additive, seed-free auth core. Legacy personal-record tables are not consulted.
CREATE TABLE IF NOT EXISTS auth_actors (
    actor_id UUID PRIMARY KEY,
    credential_digest TEXT NOT NULL UNIQUE CHECK (credential_digest ~ '^[a-f0-9]{64}$')
);
CREATE TABLE IF NOT EXISTS auth_actor_scopes (
    actor_id UUID NOT NULL REFERENCES auth_actors(actor_id) ON DELETE CASCADE,
    scope TEXT NOT NULL CHECK (scope ~ '^[a-z][a-z0-9_-]{0,63}$'),
    PRIMARY KEY (actor_id, scope)
);
