<<<<<<< HEAD
# Uptime Monitor

A dependency-free Python command-line tool that checks websites concurrently, records each result locally, and reports uptime and average response time.

## What it demonstrates

- Concurrent HTTP requests with `ThreadPoolExecutor`
- Input validation and clear command-line errors
- Local JSON persistence with safe file replacement
- Automated unit tests via GitHub Actions

## Requirements

Python 3.10 or newer. No packages need to be installed.

## Run it

1. Copy the example configuration:

   ```powershell
   Copy-Item sites.example.json sites.json
   ```

2. Edit `sites.json` and add the websites you want to check.

3. Run a check:

   ```powershell
   python monitor.py check
   ```

4. See the accumulated report:

   ```powershell
   python monitor.py report
   ```

Useful options:

```powershell
python monitor.py check --timeout 5
python monitor.py check --config my-sites.json --history data/my-history.json
```

The command returns exit code `0` when every site is up and `1` if at least one is down. That makes it suitable for a scheduled task or CI job.

## Example configuration

```json
{
  "sites": [
    { "name": "My API", "url": "https://api.example.com/health" },
    { "name": "My site", "url": "https://example.com" }
  ]
}
```

## Test

```powershell
python -m unittest discover -s tests -v
```

## Next ideas

- Add email or Discord alerts after consecutive failed checks.
- Add SQLite storage and a small Flask dashboard.
- Schedule `check` through Windows Task Scheduler or GitHub Actions.
=======
# uptime-monitor
>>>>>>> origin/main
