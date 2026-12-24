import os
from pathlib import Path


def _chromium_candidates():
    roots = []
    configured = os.environ.get('PLAYWRIGHT_BROWSERS_PATH')
    if configured and configured != '0':
        roots.append(Path(configured))
    roots.extend([
        Path.home() / 'AppData' / 'Local' / 'ms-playwright',
        Path.home() / '.cache' / 'ms-playwright',
    ])
    patterns = (
        'chromium-*/chrome-win64/chrome.exe',
        'chromium-*/chrome-linux/chrome',
        'chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe',
        'chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell',
    )
    found = []
    for root in roots:
        for pattern in patterns:
            found.extend(path for path in root.glob(pattern) if path.is_file())
    for system_path in (
        Path('/usr/bin/chromium'),
        Path('/usr/bin/chromium-browser'),
        Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),
        Path('C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'),
    ):
        if system_path.is_file():
            found.append(system_path)
    return sorted(set(found), reverse=True)


def launch_chromium(playwright, args):
    candidates = _chromium_candidates()
    options = {'headless': True, 'args': args}
    if candidates:
        options['executable_path'] = str(candidates[0])
    return playwright.chromium.launch(**options)
