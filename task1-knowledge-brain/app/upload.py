"""Extract text from small PDFs in a disposable process with hard resource limits."""

import resource
import sys
from io import BytesIO

from pypdf import PdfReader

resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
resource.setrlimit(resource.RLIMIT_CPU, (6, 6))

reader = PdfReader(BytesIO(sys.stdin.buffer.read(1400001)), strict=True)
if reader.is_encrypted or len(reader.pages) > 80:
    sys.exit(1)
text = "\n".join(f"## Page {i}\n{page.extract_text()}" for i, page in enumerate(reader.pages, 1))
if len(text) > 60000 or not any(
    line.strip() and not line.startswith("## Page ") for line in text.splitlines()
):
    sys.exit(1)
print(text)
