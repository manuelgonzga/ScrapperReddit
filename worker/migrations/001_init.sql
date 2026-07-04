CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE keywords (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    text TEXT NOT NULL,
    threshold INTEGER NOT NULL DEFAULT 60,
    active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE notification_channels (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    type TEXT NOT NULL CHECK (type IN ('discord', 'telegram')),
    target TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE hits (
    id SERIAL PRIMARY KEY,
    keyword_id INTEGER NOT NULL REFERENCES keywords(id),
    post_url TEXT NOT NULL,
    subreddit TEXT NOT NULL,
    original_text TEXT NOT NULL,
    score INTEGER NOT NULL,
    suggested_reply TEXT,
    notified BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_keywords_active ON keywords(active);
CREATE INDEX idx_notification_channels_user_active ON notification_channels(user_id, active);
CREATE INDEX idx_hits_keyword_id ON hits(keyword_id);
