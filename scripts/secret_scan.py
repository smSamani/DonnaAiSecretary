import os
import re
import sys
from pathlib import Path

PATTERNS = {
    "Telegram Token": re.compile(r"\b\d{9,10}:[A-Za-z0-9_-]{35}\b"),
    "OpenAI/Anthropic API Key": re.compile(r"\bsk-[a-zA-Z0-9]{32,}\b"), # secret-allowlist
    "Private Key": re.compile(r"-----BEGIN .* PRIVATE KEY-----"), # secret-allowlist
    "Basic Auth URL": re.compile(r"://[a-zA-Z0-9_]+:[a-zA-Z0-9_]+@")
}

IGNORED_DIRS = {".git", "__pycache__", "venv", ".venv", ".gemini", "node_modules"}
IGNORED_FILES = {".env.example", ".env"}

def scan_file(filepath: Path) -> list:
    issues = []
    try:
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            for i, line in enumerate(f, 1):
                if "secret-allowlist" in line:
                    continue
                for name, pattern in PATTERNS.items():
                    if pattern.search(line):
                        issues.append((i, name))
    except Exception:
        pass
    return issues

def scan_directory(root: Path):
    all_issues = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for filename in filenames:
            if filename in IGNORED_FILES:
                continue
            if filename.startswith("."):
                continue
            
            filepath = Path(dirpath) / filename
            issues = scan_file(filepath)
            if issues:
                all_issues[filepath] = issues
    return all_issues

def main():
    root = Path(__file__).parent.parent
    issues = scan_directory(root)
    
    if issues:
        print("❌ SECRETS DETECTED!")
        for filepath, file_issues in issues.items():
            rel_path = filepath.relative_to(root)
            for line_no, issue_type in file_issues:
                print(f"  {rel_path}:{line_no} -> {issue_type}")
        sys.exit(1)
    else:
        print("✅ No secrets detected.")
        sys.exit(0)

if __name__ == '__main__':
    main()
