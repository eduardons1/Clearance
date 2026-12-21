-- Local accounts for offline sign-in.
-- Principals stay strings: user:<users.id> and group:<account_groups.key>.
-- Renaming a username or a group display name does not change access.
-- "groups" is reserved in PostgreSQL, so the table is account_groups.

CREATE TABLE account_groups (
    key         text PRIMARY KEY
                CHECK (key ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- Every account belongs to this group. Other groups are created by a director.
INSERT INTO account_groups (key, name) VALUES ('all-employees', 'All employees');

CREATE TABLE users (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username       text NOT NULL,
    -- null until the account is activated
    password_hash  text,
    role           text NOT NULL CHECK (role IN ('director', 'employee')),
    may_upload     boolean NOT NULL DEFAULT false,
    active         boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX users_username_lower_idx ON users (lower(username));

CREATE TABLE user_groups (
    user_id    uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    group_key  text NOT NULL REFERENCES account_groups (key),
    PRIMARY KEY (user_id, group_key)
);

CREATE INDEX user_groups_group_key_idx ON user_groups (group_key);

CREATE TABLE sessions (
    token_hash  text PRIMARY KEY,
    user_id     uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at  timestamptz NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX sessions_user_id_idx ON sessions (user_id);
CREATE INDEX sessions_expires_at_idx ON sessions (expires_at);

-- One outstanding invite per user. A new key replaces the row. Used, cancelled,
-- or expired invites are deleted so the hash does not remain.
CREATE TABLE invites (
    user_id     uuid PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    key_hash    text NOT NULL UNIQUE,
    expires_at  timestamptz NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- Keyed by the typed username, including names that do not exist.
CREATE TABLE login_attempts (
    username         text PRIMARY KEY,
    failures         int NOT NULL DEFAULT 0 CHECK (failures >= 0),
    next_allowed_at  timestamptz,
    updated_at       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE setup_codes (
    code_hash   text PRIMARY KEY,
    expires_at  timestamptz NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- Account events. Document-access logging comes later and must not store content.
CREATE TABLE audit_log (
    id         bigserial PRIMARY KEY,
    at         timestamptz NOT NULL DEFAULT now(),
    actor_id   uuid REFERENCES users (id),
    action     text NOT NULL,
    target_id  uuid,
    detail     jsonb
);

CREATE INDEX audit_log_at_idx ON audit_log (at);
