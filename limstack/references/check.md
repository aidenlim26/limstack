# A source lint with a failing case

For a merge conflict rule, create .limstack/checks/ls-001.py with the following content. Adapt file selection to the repository. The example inspects tracked Python files.

```python
from pathlib import Path
import json
import re
import subprocess
import sys

if sys.argv[1] == "--current":
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "*.py"]).split(b"\0")
    inputs = [Path(f.decode()) for f in files if f and not f.startswith(b".limstack/fixtures/")]
else:
    inputs = [Path(sys.argv[1]) / "input.json"]

for source in inputs:
    source_text = source.read_text()
    if sys.argv[1] != "--current":
        source_text = json.loads(source_text)
    if re.search(r"^(?:<{7}|>{7}|={7})(?:\s|$)", source_text, re.M):
        print("ls-001")
        print("Resolve conflict markers in", source)
        sys.exit(1)
```

Place input.json in each of the three fixture directories. Store each source string as JSON so Git can check the fixture file itself. Use an actual conflict marker for bad, resolved source for fixed and a valid comparison for valid. The runner rejects a checker crash, an incorrect diagnostic and a checker that rejects valid input.
