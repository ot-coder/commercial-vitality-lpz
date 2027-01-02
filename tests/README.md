# How to read and extend a test

Start with [the annual change tests](test_indicator.py). From the repository root, run one case.

```sh
python3 -m unittest -v tests.test_indicator.AnnualChangeTests.test_one_more_firm_from_19_withholds_only_the_percentage
```

The test gives [annual_change](../ihk/indicator.py) a previous count of 19 and
a current count of 20. The increase is one firm. The earlier count is below
20, so we expect a blank percentage and the status `withheld`.

Each assertion checks a separate part of that expectation. If someone
accidentally tested the current count against 20, the absolute change would
still pass, but the percentage assertions would fail.

Run `python3 -m unittest -v tests.test_indicator` to see the related cases.
The next case moves the starting count to 20 and keeps the increase at one.
The expected percentage becomes 5%.

## Write your own case

1. Choose one mistake you want to catch. For example, a program might treat
   an unchanged count as missing because the difference is zero.
2. Work out the expected absolute change, percentage and status by hand
   for 25 firms in both years.
3. Add a method whose name begins with `test_` to `AnnualChangeTests`.
   Call the function once. Use `self.assertEqual` for an exact value and
   `self.assertIsNone` for an unavailable number. Keep the expected answers
   independent of the function being tested.
4. Run that method by name, then run `python3 -m unittest discover -v`.
   A failed assertion shows the actual and expected values. An error means
   the test could not finish, so read the traceback first.

## What the other tests protect

| Test file | Mistake it can catch |
|---|---|
| [Table](test_table.py) | Comparing a neighbourhood with the wrong sector or crossing a missing year |
| [Validation](test_validation.py) | Counting exact copies twice or discarding a conflicting observation |
| [Snapshots](test_snapshots.py) | Recording a new version just because the source changed the order of its rows |
| [Storage](test_storage.py) | Overwriting an existing object or accepting a truncated download |
| [Retrieval](test_retrieval.py) | Checking too soon, or counting a failed attempt as a successful check |
| [Pipeline](test_pipeline.py) | Losing copies from a snapshot, changing removal counts on replay or promoting an incomplete table |
| [Runner](test_runner.py) | Misreporting how many rows cleaning removed or damaging the last usable preview |
| [Pilot comparison](test_pilot_comparison.py) | Changing even one of the 63 published 2009 totals or the archived extract checksum |

[The example data](fixtures.py) is generated locally. Tests use temporary folders
and a simulated storage client. One optional test reads the existing
`.ihk-local/leipzig.json` and skips if that file is absent. It never downloads
a second copy or runs the pilot's `main()`.

If the pilot and pipeline agree with one another but the original GitHub
checksum differs, investigate a possible source revision before changing any
expected value. A hash difference alone does not establish which records changed.
