"""Compares docs/features.md with the settings in the code, before a release.

  python -I tools/release/check_settings.py         exit code 1 when something is missing or differs

- every setting of src/core/config.cpp, and every key that src/ reads from dw6overhaul.ini by itself, is named in features.md;
- every setting of the menu (src/gfx/menu_items.cpp) has a text for players there, and in features.md a row with its page
  and name as the menu shows them ("Graphics > Anti-aliasing") and with its real default.

Standard library only; reads, never writes.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# read from another program's file, or the game's own notes in the ini: not for players
NOT_OURS = {'Limit', 'LimitDenominator', 'resolution_list', 'resolution_migrated', 'officer_slot42'}
CONSTANTS = {'DW6OV_WINDOW_BORDERLESS': 1.0, 'DW6OV_PROMPTS_AUTO': 0.0}


def read(*rel):
    with open(os.path.join(REPO, *rel), encoding='utf-8', errors='replace') as f:
        return f.read()


def fields():
    """key -> default, from the table in config.cpp"""
    found = re.findall(r'^\s+[UF]\((\w+), "\w+", ([\w.]+),', read('src', 'core', 'config.cpp'), re.M)
    return {k: CONSTANTS[d] if d in CONSTANTS else float(d) for k, d in found}


def own_keys():
    """keys that the sources read without the table"""
    out = set()
    for root, _dirs, files in os.walk(os.path.join(REPO, 'src')):
        for name in files:
            if name.endswith('.cpp'):
                out.update(re.findall(r'GetPrivateProfile(?:Int|String)W\(\s*L"\w+",\s*L"(\w+)"', read(os.path.join(root, name))))
    return out - NOT_OURS


def menu():
    """[(page, name, key, has a text, {value: label})]"""
    text = read('src', 'gfx', 'menu_items.cpp')
    lists = {n: {float(v): label for label, v in re.findall(r'\{"([^"]+)", (\d+)\}', body)}
             for n, body in re.findall(r'constexpr Choice (\w+)\[\] = \{(.*?)\};', text, re.S)}
    out = []
    for m in re.finditer(r'\{Page::k(\w+), "[^"]*", "(\w+)", "([^"]+)",\s*((?:"(?:[^"\\]|\\.)*"\s*)+),\s*(\w+|\{\})', text):
        out.append((m[1], m[3], m[2], len(m[4].strip()) > 20, lists.get(m[5], {})))
    return out


def shows(cell, value, label):
    """does the Default cell of the row say this value?"""
    if label and label.lower() in cell.lower():
        return True
    return any(abs(float(n) - value) < 1e-6 for n in re.findall(r'\d+(?:\.\d+)?', cell))


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    doc, defaults, items, bad = read('docs', 'features.md'), fields(), menu(), []
    if len(defaults) < 60 or len(items) < 35:
        raise SystemExit('config.cpp or menu_items.cpp could not be read (%d settings, %d in the menu)' % (len(defaults), len(items)))
    for key in sorted(set(defaults) | own_keys()):
        if not re.search(r'\b%s\b' % key, doc):
            bad.append('%s: not in features.md' % key)
    rows = [[c.strip() for c in line.strip('|').split(' | ')] for line in doc.split('\n') if line.startswith('| ')]
    for page, name, key, text, labels in items:
        if key not in defaults:
            bad.append('%s: in the menu, not in config.cpp' % key)
            continue
        if not text:
            bad.append('%s: no text for players in the menu' % key)
        place = re.compile(r'%s > (?:Advanced > )?%s' % (page, re.escape(name)))
        mine = [r for r in rows if len(r) >= 6 and place.search(r[3]) and '`%s' % key in r[3] or
                len(r) >= 6 and place.search(r[3]) and re.search(r'\b%s`' % key, r[3])]
        if not mine:
            bad.append('%s: no row with "%s > %s" and the key in the column Switch' % (key, page, name))
        elif not any(shows(r[4], defaults[key], labels.get(defaults[key], '')) for r in mine):
            bad.append('%s: the default is %g%s, features.md says "%s"' % (
                key, defaults[key], ' (%s)' % labels[defaults[key]] if defaults[key] in labels else '', mine[0][4]))
    for line in bad:
        print(line)
    print('%d settings, %d of them in the menu: %s' % (len(defaults), len(items), '%d to correct' % len(bad) if bad else 'features.md agrees'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
