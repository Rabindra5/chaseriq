"""Start a local-only development server. Load .env without an extra dependency."""
from pathlib import Path
import os
env_file = Path(__file__).resolve().parent / ".env"
for line in env_file.read_text().splitlines() if env_file.exists() else []:
    line=line.strip()
    if line and not line.startswith("#") and "=" in line:
        key,val=line.split("=",1)
        os.environ.setdefault(key.strip(),val.strip().strip('"').strip("'"))
import uvicorn
if __name__=="__main__":
    uvicorn.run("app.main:app",host="127.0.0.1",port=8000)
