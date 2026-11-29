"""The test report (STUDIO_TEST_REPORT) as Markdown for the run's summary page: the counts, and each part skipped on
this runner and why, so the counts are never read as full coverage."""
import json
import sys

report = json.load(open(sys.argv[1], encoding="utf-8"))
print(f"### {sys.argv[2]}\n\n{report['passed']} passed, {report['failed']} failed.\n")
if report["skipped"]:
    print(f"Skipped on this runner ({len(report['skipped'])} parts, not counted):\n")
    for item in report["skipped"]:
        print(f"- {item['part']}: {item['why']}")
    print("\nA fully equipped machine runs them; see docs/TESTS.md.")
