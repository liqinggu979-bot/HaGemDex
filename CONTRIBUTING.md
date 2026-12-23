# Contributing

Use the source archive or clone. Python 3.11+, Git and Node.js 20+ are sufficient for development. Use npm ci in frontend to install pinned dependencies. Run from the repository root:

```sh
npm ci --prefix frontend
npm run build --prefix frontend
python -B -m unittest discover -s tests
python scripts/validate.py
python scripts/preview.py
python scripts/release.py --check
```

The preview uses local headless Chrome, a loopback page and synthetic messages. Set CHROME_BIN if needed. Use --capture only to refresh the screenshots with synthetic data. Keep the installed plugin out of development directories. The release script checks the Git index and reachable history. Stage intended changes first. Keep the board and license texts synchronized with the lockfile.

Test cancellation, duplicated delivery, permissions and cross-conversation behavior for workflow changes. Use an anonymous author and GitHub noreply address for public commits. Describe any changes to third-party files and include license updates. Avoid sharing data from real chats.
