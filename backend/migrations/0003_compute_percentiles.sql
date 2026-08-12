-- Deployment cost, in the shape section 11 asks for.
--
-- Section 11's third measured number is deployment cost, and it says "median and
-- range, never one number". `jobs.compute_s` cannot answer that. It is a running
-- sum over triplets, so a job of 299 triplets at 265 ms and a job of 298 at
-- 265 ms plus one at 94 seconds produce the same figure and mean opposite
-- things. That is not hypothetical: it is exactly how the 2.2x throughput gap
-- of 2026-08-11 was manufactured, and it took a 3000 frame profiling run to
-- establish that the code was never the cause.
--
-- Why `compute_max_ms` and not just two percentiles. The stall that started all
-- this was one triplet in 299, which is the 99.7th percentile: p95 would have
-- sailed straight past it. A percentile pair describes the body of the
-- distribution and is blind to precisely the event that corrupts the mean. Max
-- is also half of the "range" section 11 asks for, so it is not an extra.
--
-- Why `compute_n`. A percentile without the count it was taken over is a number
-- without a denominator, and this project does not ship those. It is also what
-- makes p95 interpretable: at n=20 the 95th percentile is the second slowest
-- sample and says very little.
--
-- `compute_s` is kept. The total time in inference is still the right numerator
-- for "what did this job cost", and it is what `wall_clock_s` should be compared
-- against to see how much of a job was not inference. What it stops being is the
-- throughput figure.
--
-- All nullable, and deliberately. A handler that does not report per call timing
-- leaves them null rather than having a total stand in for a distribution, for
-- the same reason `compute_s` is null when a handler does not report it: a
-- fabricated distribution is worse than an absent one.

begin;

alter table jobs
  add column compute_n       int,
  add column compute_p50_ms  numeric,
  add column compute_p95_ms  numeric,
  add column compute_max_ms  numeric;

-- A count of calls cannot be negative, and a duration cannot be either. These
-- are cheap and they catch a unit error at the boundary: seconds written into a
-- milliseconds column is not caught, but a sign flip or a garbage default is.
alter table jobs
  add constraint jobs_compute_n_is_counted
    check (compute_n is null or compute_n >= 0),
  add constraint jobs_compute_percentiles_are_durations
    check (
      (compute_p50_ms is null or compute_p50_ms >= 0) and
      (compute_p95_ms is null or compute_p95_ms >= 0) and
      (compute_max_ms is null or compute_max_ms >= 0)
    );

-- Ordering is a property of the statistics themselves, not of the workload, so
-- a violation means the producer is wrong rather than the machine being odd.
alter table jobs
  add constraint jobs_compute_percentiles_are_ordered
    check (
      compute_p50_ms is null or compute_p95_ms is null or
      compute_p95_ms >= compute_p50_ms
    ),
  add constraint jobs_compute_max_is_the_maximum
    check (
      compute_max_ms is null or compute_p95_ms is null or
      compute_max_ms >= compute_p95_ms
    );

-- A distribution needs the count it came from. Reporting percentiles without
-- `compute_n` is the gap this column exists to close, so the schema refuses it
-- rather than trusting the handler to remember.
alter table jobs
  add constraint jobs_compute_percentiles_carry_their_n
    check (
      (compute_p50_ms is null and compute_p95_ms is null and compute_max_ms is null)
      or compute_n is not null
    );

comment on column jobs.compute_n is
  'Timed inference calls behind the percentiles. The denominator.';
comment on column jobs.compute_p50_ms is
  'Median milliseconds per inference call. The throughput figure; compute_s is not.';
comment on column jobs.compute_p95_ms is
  '95th percentile milliseconds per inference call.';
comment on column jobs.compute_max_ms is
  'Slowest single inference call. Catches the machine stall a percentile misses.';

commit;
