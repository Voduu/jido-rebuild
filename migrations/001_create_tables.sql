-- The two tables of design doc 11.2. Timestamps are UTC Unix seconds.

-- The deck mirror: one row per note of the configured note types.
CREATE TABLE known_words (
    note_id INTEGER PRIMARY KEY,
    note_type TEXT NOT NULL,
    expression TEXT NOT NULL,
    reading TEXT NOT NULL,
    meaning TEXT NOT NULL,
    is_known INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

-- The generation log: one row per sentence attempt.
CREATE TABLE generation_attempts (
    id INTEGER PRIMARY KEY,
    word TEXT NOT NULL,
    reading TEXT NOT NULL,
    meaning TEXT NOT NULL,
    attempt_number INTEGER NOT NULL,
    -- Both are empty strings when there is no sentence.
    japanese TEXT NOT NULL,
    english TEXT NOT NULL,
    -- A JSON list. NULL means the attempt was not checked.
    unknown_words TEXT,
    kept INTEGER NOT NULL CHECK (kept IN (0, 1)),
    -- NULL means the structure of the reply passed.
    problem TEXT CHECK (
        problem IS NULL
        OR problem IN ('invalid_json', 'missing_field', 'no_span', 'api_error')
    ),
    prompt_version TEXT NOT NULL,
    model TEXT NOT NULL,
    jmdict_version TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
