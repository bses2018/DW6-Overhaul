# SPDX-License-Identifier: GPL-2.0-or-later
"""launcher/data/settings.json: the settings of the overhaul's menu in the game and the values they come with, for the
launcher's "Reset all settings".

    python -I launcher/make_settings.py            writes the file
    python -I launcher/make_settings.py --check    exit code 1 when the file is older than the menu

Reads src/gfx/menu_items.cpp (which settings) and src/core/config.cpp (sections, defaults). Standard library only.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, 'data', 'settings.json')
NAMES = {'DW6OV_WINDOW_BORDERLESS': 1, 'DW6OV_PROMPTS_AUTO': 0}


def read(*path):
    with open(os.path.join(ROOT, *path), encoding='utf-8') as f:
        return f.read()


def number(text):
    x = NAMES[text] if text in NAMES else float(text.rstrip('f'))
    return int(x) if x == int(x) else x


def build():
    fields = {m[1]: (m[2], number(m[3])) for m in re.finditer(r'\b[UF]\((\w+), "(\w+)", ([\w.]+),', read('src', 'core', 'config.cpp'))}
    keys = re.findall(r'\{Page::k\w+, "[^"]*", "(\w+)",', read('src', 'gfx', 'menu_items.cpp'))
    if len(keys) < 30:
        raise SystemExit('menu_items.cpp could not be read: %d settings' % len(keys))
    out = [{'section': fields[key][0], 'key': key, 'default': fields[key][1]} for key in keys]
    return json.dumps({'about': 'Made by launcher/make_settings.py from the in-game menu; do not edit.', 'settings': out},
                      indent=1, ensure_ascii=False) + '\n'


def main(argv):
    text = build()
    if argv == ['--check']:
        try:
            with open(OUT, encoding='utf-8', newline='') as f:
                same = f.read() == text
        except OSError:
            same = False
        print('settings.json is %s' % ('up to date' if same else 'OLD: run launcher/make_settings.py'))
        return 0 if same else 1
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('%d settings' % len(json.loads(text)['settings']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
