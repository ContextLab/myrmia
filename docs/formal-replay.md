# Structural replay scale protocol

This protocol measures the disk-backed replay of a typed, frozen structural
stream. A controller supplies a separate key, exact anchor and snapshot. The
checker verifies original byte chunks and occurrence digests, disjoint reads,
ordered unique handoffs, current conjunctive premise links and a terminal
commitment. It does not measure native inference, prompt decoding, publication,
or the generation of a kernel proof. No paged Lean assurance follows from
passing this gate. SQLite and its storage operations remain trusted.

## Predeclared upper gate

* Run on the local Apple M2 Max with 96 GiB RAM and an APFS SSD. Use the
  checkout's Python 3.12 interpreter with no add-on runtime dependencies.
* Use a 13,107,200-byte corpus, 3,200 ordered reads and at least 1,000,000
  prerequisite edges, with an additional smaller case. Include empty
  occurrences and duplicate content. Force the edge join to disk with a
  2 MiB SQLite cache. Use pages of 37 and 251 records. Cap a record at
  128 KiB. Bound auxiliary disk including the stream and checkpoint at 512 MiB,
  cumulative replay time at 180 seconds, and peak process RSS at 384 MiB.
* Check uninterrupted and forced midstream checkpoint/restart runs. Test
  a valid stream and a freshly sealed final invalidation affecting the
  terminal result. Reject the latter for stale support. Require agreement
  with a separate in-memory reference on acceptance, error and commitment.
  Treat budget stops as failures in both cases. Test low caps separately.
* Use separate fresh processes to isolate peak memory. Cumulative time
  includes saving, loading and authenticating checkpoints and the intervening
  pause. Restarts use the same host monotonic clock within a single boot. The reference is timed
  separately. Only report a passed gate for measured cases.

## Observations

The local matrix ran 16 cases. Both page sizes and both execution schedules
agreed with the reference at 409,600 bytes with 25,000 edges and 13,107,200
bytes with 1,000,000 edges. The upper case included 3,200 nonempty reads and
one empty read. All four large valid replays accepted. All four freshly sealed
variants rejected the invalidation with `Stale support`. No budget stop counted
as a pass. Timings include process startup and, for restarts, two processes.

| Upper case | Page records | Maximum wall time | Peak replay RSS | Maximum measured disk |
| --- | ---: | ---: | ---: | ---: |
| Fresh | 37 | 2.359 s | 33.9 MiB | 55.4 MiB |
| Restarted | 37 | 2.518 s | 37.7 MiB | 55.4 MiB |
| Fresh | 251 | 2.023 s | 34.0 MiB | 55.3 MiB |
| Restarted | 251 | 2.130 s | 36.9 MiB | 55.3 MiB |

The stream commits position and canonical event bytes in a SHA-256 chain.
The controller separately authenticates the head, length, snapshot, candidate,
format version and replay mode. The scratch database starts empty. A committed
checkpoint authenticates its complete database hash, preceding checkpoint,
cursor, prefix, phase, occurrence, unfinished byte interval, handoff position,
graph counts, page size and cumulative budget. Restart rechecks the prefix and
reconstructs unfinished hash states from checked chunks. Peak RSS comes from
the OS high-water mark. Disk usage is sampled at page boundaries, including
the stream, database, SQLite journal when present and checkpoint. The figures
exclude the separately run in-memory reference and fixture producer.

These fixtures exercise the typed structural stream, including real disk
joins. They contain synthetic bytes and graph edges. Native prefill, the full
journal translator and the finite Lean certificate require separate gates.
