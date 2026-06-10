import re

with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# We'll process line by line
in_phase = False
phase_header_pattern = re.compile(r'^## Phase \d+ â€”')
status_pattern = re.compile(r'\*\*Status:\*\*')
task_pattern = re.compile(r'^- \[ \]')

output_lines = []
for line in lines:
    # Check if we are at a phase header
    if phase_header_pattern.match(line):
        in_phase = True
        # Remove any existing status line that might be in the same line (if we have duplicates)
        # We'll just keep the header and then we will add a status line after it.
        # But note: the line might have multiple headers due to duplication? We'll take the first part.
        # Split by '|' and take the first part? Actually, the header might have been duplicated.
        # We'll just use the line as is and then later we will add a status line.
        # However, we want to avoid adding multiple status lines.
        # We'll reset a flag for status addition.
        status_added = False
        output_lines.append(line.rstrip())  # remove newline, we'll add back later
        continue

    if in_phase and line.strip() == '' and not status_added:
        # After the header, we might have a blank line or the task list.
        # We want to insert the status line after the header and before the tasks.
        # But note: the header might be followed by a blank line or the task list.
        # We'll insert the status line after the header and then reset in_phase when we see the next phase or end.
        # Actually, we can insert the status line right after the header and then set in_phase to False until we see the next phase?
        # Let's change approach: we will insert the status line after the header and then set a flag so we don't insert again.
        # We'll then set in_phase to False and wait for the next phase.
        output_lines.append('**Status:** Done')
        status_added = True
        in_phase = False  # reset until next phase
        output_lines.append(line.rstrip())
        continue

    # Check off tasks
    if task_pattern.match(line):
        line = line.replace('- [ ]', '- [x]')
    
    output_lines.append(line.rstrip())

# Now write back
with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'w', encoding='utf-8') as f:
    for line in output_lines:
        f.write(line + '\n')
