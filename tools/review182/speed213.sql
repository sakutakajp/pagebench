CREATE TABLE pagebench_staging_speed213_v3 (
  series TEXT NOT NULL CHECK(series='PB_STAGING_SPEED_213_V3'),
  build_sha TEXT NOT NULL CHECK(length(build_sha)=40),
  plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256)=64),
  profile_sha256 TEXT NOT NULL CHECK(length(profile_sha256)=64),
  idx INTEGER NOT NULL CHECK(idx BETWEEN 0 AND 212),
  run_id TEXT NOT NULL, job_id TEXT NOT NULL, attempt INTEGER NOT NULL CHECK(attempt=1),
  head_sha TEXT NOT NULL CHECK(length(head_sha)=40),
  reservation_sha256 TEXT NOT NULL CHECK(length(reservation_sha256)=64),
  artifact_id TEXT NOT NULL UNIQUE,
  zip_sha256 TEXT NOT NULL CHECK(length(zip_sha256)=64),
  report_sha256 TEXT NOT NULL CHECK(length(report_sha256)=64),
  report_json TEXT NOT NULL,
  PRIMARY KEY(series,build_sha,plan_sha256,profile_sha256,idx),
  UNIQUE(run_id,attempt,idx)
) STRICT;
