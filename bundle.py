import os

OUTPUT_FILE = "project_bundle.txt"
MAX_FILE_SIZE_KB = 500  # Skip large data files

SKIP_DIRS = {
    ".git", ".venv", "venv", "env", "__pycache__", "node_modules",
    ".idea", ".vscode", "dist", "build", ".next", ".cache"
}

INCLUDE_EXTS = {
    ".py", ".html", ".css", ".js", ".ts", ".jsx", ".tsx",
    ".json", ".md", ".txt", ".yml", ".yaml", ".toml", ".sql", ".sh"
}

SKIP_FILES = {OUTPUT_FILE, "bundle.py", ".env", "package-lock.json", "yarn.lock"}

count = 0

with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
    for root, dirs, files in os.walk("."):
        # Modify dirs in-place to skip unwanted folders
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)

        for filename in sorted(files):
            if filename in SKIP_FILES:
                continue

            ext = os.path.splitext(filename)[1].lower()
            if ext not in INCLUDE_EXTS and filename not in {"Dockerfile", "Makefile", "Procfile"}:
                continue

            filepath = os.path.join(root, filename)
            size_kb = os.path.getsize(filepath) / 1024
            if size_kb > MAX_FILE_SIZE_KB:
                continue

            rel_path = os.path.relpath(filepath, ".")
            out.write(f"\n{'=' * 60}\nFILE: {rel_path}\n{'=' * 60}\n")

            try:
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    out.write(f.read())
                out.write("\n")
                count += 1
            except Exception as e:
                out.write(f"[Could not read file: {e}]\n")

final_kb = os.path.getsize(OUTPUT_FILE) / 1024
print(f"Done! Bundled {count} files into {OUTPUT_FILE} ({final_kb:.1f} KB).")