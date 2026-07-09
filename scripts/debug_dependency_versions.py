import sys
import importlib.metadata

def check_package(name: str):
    try:
        version = importlib.metadata.version(name)
        print(f"[OK] {name}: {version}")
        return True, version
    except importlib.metadata.PackageNotFoundError:
        print(f"[MISSING] {name} is not installed.")
        return False, None

def main():
    print("--- Dependency & Version Check ---")
    print(f"[OK] python: {sys.version.split()[0]}")
    
    packages = [
        "langchain",
        "langchain-google-genai",
        "langgraph",
        "langgraph-checkpoint-postgres",
        "pydantic",
        "pydantic-settings",
        "sqlalchemy",
        "alembic",
        "aiogram",
        "fastapi",
        "pytest",
        "pytest-asyncio",
        "pgvector"
    ]
    
    for pkg in packages:
        check_package(pkg)

if __name__ == '__main__':
    main()
