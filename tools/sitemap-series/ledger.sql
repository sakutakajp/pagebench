CREATE TABLE pagebench_sitemap_v1_batch (
    run TEXT PRIMARY KEY, shard INTEGER NOT NULL CHECK(shard BETWEEN 0 AND 14),
    manifest TEXT NOT NULL, plan TEXT NOT NULL, series TEXT NOT NULL
) STRICT;
CREATE TABLE pagebench_sitemap_v1_attempt (
    ix INTEGER NOT NULL CHECK(ix BETWEEN 0 AND 212),
    number INTEGER NOT NULL CHECK(number BETWEEN 1 AND 2),
    run TEXT NOT NULL REFERENCES pagebench_sitemap_v1_batch(run), target TEXT NOT NULL,
    bound TEXT NOT NULL UNIQUE, started INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('ACTIVE','CLOSED','UNCERTAIN')),
    reason TEXT, ended INTEGER,
    PRIMARY KEY(ix,number), UNIQUE(ix,run)
) STRICT;
CREATE UNIQUE INDEX pagebench_sitemap_v1_single_host_active ON pagebench_sitemap_v1_attempt((1)) WHERE state IN ('ACTIVE','UNCERTAIN');
CREATE TABLE pagebench_sitemap_v1_verified_result (
    ix INTEGER PRIMARY KEY, number INTEGER NOT NULL, bound TEXT NOT NULL UNIQUE,
    artifact_id TEXT NOT NULL, member TEXT NOT NULL, zip_sha256 TEXT NOT NULL, member_sha256 TEXT NOT NULL,
    report_json TEXT NOT NULL, UNIQUE(artifact_id, member),
    FOREIGN KEY(ix,number) REFERENCES pagebench_sitemap_v1_attempt(ix,number)
) STRICT;
