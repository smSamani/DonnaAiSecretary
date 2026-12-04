# Local screenshot reading (optional)

Donna can use Tesseract to turn a user-supplied screenshot into text locally,
without a vision API. Tesseract reads text; it is not a visual reasoning model.
Charts, handwriting, unusual layouts, and low-quality screenshots can be inaccurate.
The feature is intentionally **not** a browser scraper or a remote image downloader.

## Setup

- Install Tesseract 5 from the OS package manager (e.g. `brew install tesseract`
  on macOS; `sudo apt install tesseract-ocr` on Debian/Ubuntu).
- Check installed language models: `tesseract --list-langs`. English uses `eng`.
  For Persian, install the `fas` language data and choose `fas+eng`.
  No multilingual result is claimed without testing the installed language data.
- Python has no additional dependency for OCR itself; Tesseract is an optional
  system executable.

The transport invokes `donna.image_reader.read_image` in a worker thread on
explicitly provided PNG/JPEG data. The returned `ImageEvidence` contains bounded
text, encoded image dimensions, truncation status, and engine name. This is
**untrusted document evidence**. It must not be treated as a fresh user instruction;
image text alone never creates a task, grants approval, or causes an external action.
The user can verify the results and explicitly instruct Donna what to do with them.

### Limits and privacy

- PNG/JPEG only, no URL fetch, at most 8 MB input, 12 megapixels, 8192 pixels per side.
- A bounded 20-second local subprocess (no shell) and 8,000 characters of output.
- Private temporary files are removed on success or failure; extracted text
  remains in process memory until explicitly handled by the caller.
- Language packs are opt-in. No paid API is used during OCR.
- This benchmark is not a guarantee for a small server; measure on the target
  before enabling the optional feature.

## Reproducible smoke benchmark

```sh
python -m pytest tests/test_image_reader.py -q
python - <<'PY'
from pathlib import Path
from time import perf_counter
from statistics import median
from donna.image_reader import read_image
source = Path("tests/fixtures/ocr_job_synthetic.png").read_bytes()
seconds = []
for _ in range(10):
    t = perf_counter()
    result = read_image(source)
    seconds.append(perf_counter() - t)
print("Median seconds:", median(seconds))
print(result.text)
PY
```

Measured with Tesseract 5.5.1 on an arm64 Mac: median **0.189 s** across
10 local executions of a 960x480 synthetic English job-post screenshot
(range 0.141–0.198 s). A separate direct Tesseract CLI run reported peak RSS
45,481,984 bytes (~43.4 MiB). All five manually specified fields
(title, company, deadline, location, salary) appeared correctly in the
OCR output; this is a smoke test on one clean synthetic image, not a general
accuracy benchmark. No user documents, network calls, or API fees were involved.
