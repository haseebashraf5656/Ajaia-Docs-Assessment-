"""Start the app on the port the host gives us.

Hosts like Railway set a PORT environment variable. Reading it here in
Python is reliable — a shell-style `$PORT` in a start command is not always
expanded by the host, and uvicorn then crashes with
"'$PORT' is not a valid integer".
"""

import os

import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host="0.0.0.0", port=port)
