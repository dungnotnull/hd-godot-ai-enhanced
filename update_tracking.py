import re
with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'r', encoding='utf-8') as f:
    content = f.read()
# Update status for each phase to Done
content = re.sub(r'(## Phase \d+ â€”[^|]*\|[^|]*\|[^\n]*)', r'\1\n**Status:** Done', content)
# Check off all tasks
content = re.sub(r'- \[ \]', '- [x]', content)
with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'w', encoding='utf-8') as f:
    f.write(content)
