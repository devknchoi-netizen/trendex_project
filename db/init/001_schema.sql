CREATE TABLE IF NOT EXISTS prices (
    code    TEXT NOT NULL,
    date    DATE NOT NULL,
    close   NUMERIC NOT NULL,
    volume  BIGINT,
    PRIMARY KEY (code, date)
);

CREATE TABLE IF NOT EXISTS metrics_daily (
    code    TEXT NOT NULL,
    date    DATE NOT NULL,
    ret_1d  NUMERIC,
    vol_20d NUMERIC,
    PRIMARY KEY (code, date)
);

CREATE TABLE IF NOT EXISTS sector_returns (
    sector  TEXT NOT NULL,
    period  TEXT NOT NULL,
    ret     NUMERIC NOT NULL,
    as_of   DATE NOT NULL,
    PRIMARY KEY (sector, period, as_of)
);

CREATE TABLE IF NOT EXISTS correlation (
    window   INTEGER NOT NULL,
    code_a   TEXT NOT NULL,
    code_b   TEXT NOT NULL,
    corr     NUMERIC NOT NULL,
    as_of    DATE NOT NULL,
    PRIMARY KEY (window, code_a, code_b, as_of)
);

CREATE TABLE IF NOT EXISTS market_summary (
    period       TEXT NOT NULL,
    summary_text TEXT NOT NULL,
    payload      JSONB,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (period, created_at)
);
