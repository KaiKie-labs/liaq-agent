import os, re, sys

supplied = [
"██╗     ██╗ █████╗  ██████╗",
"██║     ██║██╔══██╗██╔═══██╗",
"██║     ██║███████║██║   ██║",
"██║     ██║██╔══██║██║▄▄ ██║",
"███████╗██║██║  ██║╚██████╔╝",
"╚══════╝╚═╝╚═╝  ╚═╝ ╚══▀▀═╝",
]

def strip_markup(text):
    return re.sub(r'\[/[^\]]*\]|\[[^\]]*\]', '', text)

# Liaq
os.environ['_LIAQ_COMMAND'] = '1'
from hermes_cli.skin_engine import get_active_skin
s = get_active_skin()
rows = [strip_markup(r) for r in s.banner_logo.splitlines()]
print("=== LIAQ banner_logo (markup stripped) ===")
ok = True
for i,(got,exp) in enumerate(zip(rows,supplied),1):
    match = got == exp
    ok = ok and match
    print(f"R{i}: {got!r}  width={len(got)}  match={match}")
print("rows:", len(rows), "expected:", len(supplied))
print("EXACT MATCH:", ok and len(rows)==len(supplied))
print()
print("=== rendered with gradient markup ===")
for r in s.banner_logo.splitlines():
    print(r)
print()
print("prompt_symbol:", __import__('hermes_cli.skin_engine',fromlist=['get_active_prompt_symbol']).get_active_prompt_symbol())
print("response_label:", repr(s.get_branding('response_label')))
print("terminal_icon:", repr(__import__('hermes_cli.product_identity',fromlist=['product_terminal_icon']).product_terminal_icon()))

# Hermes
print()
os.environ.pop('_LIAQ_COMMAND', None)
from hermes_cli.skin_engine import get_active_skin as g2
from hermes_cli.product_identity import product_terminal_icon as p2
s2 = g2()
print("=== HERMES (no env) ===")
print("prompt_symbol:", __import__('hermes_cli.skin_engine',fromlist=['get_active_prompt_symbol']).get_active_prompt_symbol())
print("response_label:", repr(s2.get_branding('response_label')))
print("terminal_icon:", repr(p2()))
print("hermes default banner_logo starts with:", repr(s2.banner_logo[:38]))
