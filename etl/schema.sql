-- Starflake warehouse for the Egyptian university admissions (تنسيق) project.
-- dim_year, dim_faculty and dim_university stay denormalised (star).
-- Only the certificate branch is normalised: certificate -> stream -> system,
-- because a certificate has streams, a stream runs under a system, and the
-- system carries the total marks used for the percentage.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dim_year (
    year  INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS dim_certificate (
    certificate_id   INTEGER PRIMARY KEY,
    code             TEXT NOT NULL UNIQUE,
    name_ar          TEXT NOT NULL,
    name_en          TEXT NOT NULL,
    certificate_type TEXT NOT NULL CHECK (certificate_type IN ('academic','technical')),
    sector           TEXT NOT NULL,
    duration_years   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_stream (
    stream_id      INTEGER PRIMARY KEY,
    certificate_id INTEGER NOT NULL REFERENCES dim_certificate(certificate_id),
    code           TEXT NOT NULL,
    name_ar        TEXT NOT NULL,
    UNIQUE (certificate_id, code)
);

CREATE TABLE IF NOT EXISTS dim_system (
    system_id   INTEGER PRIMARY KEY,
    stream_id   INTEGER NOT NULL REFERENCES dim_stream(stream_id),
    year        INTEGER NOT NULL REFERENCES dim_year(year),
    code        TEXT NOT NULL CHECK (code IN ('new','old')),
    name_ar     TEXT NOT NULL,
    total_marks INTEGER,
    UNIQUE (stream_id, year, code)
);

CREATE TABLE IF NOT EXISTS dim_faculty (
    faculty_id INTEGER PRIMARY KEY,
    name_ar    TEXT NOT NULL UNIQUE,
    family     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_university (
    university_id   INTEGER PRIMARY KEY,
    name_ar         TEXT NOT NULL UNIQUE,
    governorate_ar  TEXT,
    university_type TEXT NOT NULL
        CHECK (university_type IN ('حكومي','أهلي','خاص','تكنولوجي','معهد','غير محدد'))
);

CREATE TABLE IF NOT EXISTS dim_source (
    source_id    INTEGER PRIMARY KEY,
    page_file    TEXT NOT NULL UNIQUE,
    url          TEXT NOT NULL,
    title_ar     TEXT,
    certificate  TEXT NOT NULL,
    fetched_at   TEXT,
    sha256       TEXT,
    numeric_rows INTEGER
);

CREATE TABLE IF NOT EXISTS fact_cutoff (
    fact_id         INTEGER PRIMARY KEY,
    year            INTEGER NOT NULL REFERENCES dim_year(year),
    system_id       INTEGER NOT NULL REFERENCES dim_system(system_id),
    faculty_id      INTEGER NOT NULL REFERENCES dim_faculty(faculty_id),
    university_id   INTEGER          REFERENCES dim_university(university_id),
    source_id       INTEGER NOT NULL REFERENCES dim_source(source_id),
    row_no          INTEGER NOT NULL,
    min_score       REAL,
    min_pct         REAL NOT NULL,
    admission_mode  TEXT NOT NULL CHECK (admission_mode IN ('regular','directed')),
    fee_based       INTEGER NOT NULL DEFAULT 0,
    stream_evidence TEXT NOT NULL,
    quality_flag    TEXT,
    UNIQUE (source_id, row_no, system_id)
);

CREATE INDEX IF NOT EXISTS ix_fact_year       ON fact_cutoff(year);
CREATE INDEX IF NOT EXISTS ix_fact_system     ON fact_cutoff(system_id);
CREATE INDEX IF NOT EXISTS ix_fact_university ON fact_cutoff(university_id);
CREATE INDEX IF NOT EXISTS ix_fact_faculty    ON fact_cutoff(faculty_id);

CREATE TABLE IF NOT EXISTS etl_run (
    run_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at     TEXT NOT NULL,
    finished_at    TEXT,
    status         TEXT NOT NULL DEFAULT 'running',
    pages          INTEGER DEFAULT 0,
    rows_extracted INTEGER DEFAULT 0,
    rows_loaded    INTEGER DEFAULT 0,
    rows_rejected  INTEGER DEFAULT 0,
    rows_updated   INTEGER DEFAULT 0,
    notes          TEXT
);

CREATE TABLE IF NOT EXISTS etl_reject (
    reject_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL REFERENCES etl_run(run_id),
    source     TEXT,
    row_no     INTEGER,
    raw_name   TEXT,
    raw_score  TEXT,
    reason     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_page_stat (
    run_id        INTEGER NOT NULL REFERENCES etl_run(run_id),
    source        TEXT NOT NULL,
    rows_parsed   INTEGER NOT NULL,
    rows_loaded   INTEGER NOT NULL,
    rows_rejected INTEGER NOT NULL,
    status        TEXT NOT NULL,
    PRIMARY KEY (run_id, source)
);

DROP VIEW IF EXISTS v_cutoff;
CREATE VIEW v_cutoff AS
SELECT f.fact_id, f.year, sy.code AS system, sy.name_ar AS system_ar, sy.total_marks,
       c.code AS certificate, c.name_ar AS certificate_ar, c.certificate_type, c.duration_years,
       st.code AS stream, st.name_ar AS stream_ar,
       fa.name_ar AS faculty, fa.family AS faculty_family,
       u.name_ar AS university, u.governorate_ar AS governorate, u.university_type,
       f.min_score, f.min_pct, f.admission_mode, f.fee_based,
       f.stream_evidence, f.quality_flag,
       src.url AS source_url, src.title_ar AS source_title
FROM fact_cutoff f
JOIN dim_system sy      ON sy.system_id = f.system_id
JOIN dim_stream st      ON st.stream_id = sy.stream_id
JOIN dim_certificate c  ON c.certificate_id = st.certificate_id
JOIN dim_faculty fa     ON fa.faculty_id = f.faculty_id
LEFT JOIN dim_university u ON u.university_id = f.university_id
JOIN dim_source src     ON src.source_id = f.source_id;
