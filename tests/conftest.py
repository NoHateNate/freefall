import os

# Keep tests headless-friendly; GUI tests are not required.
os.environ.setdefault("FREEFALL_TESTING", "1")
