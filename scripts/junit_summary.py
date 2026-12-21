"""Tabela Markdown z wyników testów (pliki JUnit XML) – do podsumowania joba w GitHub Actions.
Użycie: python scripts/junit_summary.py "Tytuł" reports/*.xml >> $GITHUB_STEP_SUMMARY"""
import sys

# Parsujemy własne raporty z pytest/node (nie dane z zewnątrz), więc ostrzeżenia Bandit o XML są tu fałszywe.
import xml.etree.ElementTree as ET  # nosec B405
from pathlib import Path

title, files = sys.argv[1], sys.argv[2:]
print(f"### {title}\n\n| plik | testy | błędy | pominięte | czas [s] |\n|---|---|---|---|---|")
for path in files:
    if not Path(path).is_file():          # np. testy nie wystartowały -> brak raportu
        print(f"| {path} | – | brak raportu | – | – |")
        continue
    root = ET.parse(path).getroot()  # nosec B314
    suites = [root] if root.tag == "testsuite" else root.findall("testsuite")
    tests = sum(int(s.get("tests", 0)) for s in suites)
    bad = sum(int(s.get("failures", 0)) + int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    time = sum(float(s.get("time", 0) or 0) for s in suites)
    print(f"| {path} | {tests} | {'❌ ' if bad else '✅ '}{bad} | {skipped} | {time:.1f} |")
print()
