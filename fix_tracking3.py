import re

with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# First, fix duplicated headers in the same line
# Pattern for a phase header: starts with '## Phase \d+ â€”' and then until the end of line.
# We want to replace multiple occurrences of this pattern in a line with a single one.
new_lines = []
for line in lines:
    # Find all matches of the phase header pattern in the line
    matches = list(re.finditer(r'## Phase \d+ â€”[^\n]*', line))
    if len(matches) > 1:
        # We have duplicates, we want to keep the first match and then the rest of the line after the last match?
        # Actually, we want to keep the first match and then the part of the line after the first match that is not part of a header.
        # But it's simpler: we replace the entire line with the first match and then the rest of the line after the last match?
        # However, the duplicates are adjacent? We'll just take the first match and then the rest of the line after the first match that is not a header.
        # Let's split the line by the pattern and then take the first part and the last part?
        # We'll do: split by the pattern, then the first element is the preamble, then we have alternating matches and gaps.
        # We want: preamble + first match + the last gap (which is after the last match)
        parts = re.split(r'(## Phase \d+ â€”[^\n]*)', line)
        # parts[0] is preamble, then parts[1] is first match, parts[2] is gap1, parts[3] is second match, etc.
        # We want: parts[0] + parts[1] + the last gap (which is the last element if the number of parts is odd, or the second last if even?)
        # Actually, if we have n matches, we will have 2n+1 parts.
        # We want: parts[0] + parts[1] + parts[2n] (the last part)
        if len(parts) >= 3:
            line = parts[0] + parts[1] + parts[-1]
        else:
            # Fallback: just use the first match and then the rest of the line after the first match?
            line = matches[0].group() + line[matches[0].end():]
    new_lines.append(line)

# Now we have the lines with fixed headers.
# Next, we want to add the status line after each phase header and check off tasks.
# We'll process line by line again.
output_lines = []
in_phase = False
status_added = False
for line in new_lines:
    stripped = line.strip()
    # Check if this line is a phase header
    if re.match(r'^## Phase \d+ â€”', stripped):
        in_phase = True
        status_added = False
        output_lines.append(line.rstrip())  # remove newline, we'll add back later
        continue

    if in_phase and stripped == '' and not status_added:
        # We are at the first blank line after the header, insert status
        output_lines.append('**Status:** Done')
        status_added = True
        output_lines.append(line.rstrip())
        continue

    # Check off tasks
    if stripped.startswith('- [ ]'):
        line = line.replace('- [ ]', '- [x]')
    
    output_lines.append(line.rstrip())

# If we are still in a phase at the end of the file and haven't added status, add it now.
if in_phase and not status_added:
    output_lines.append('**Status:** Done')

# Write back
with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'w', encoding='utf-8') as f:
    for line in output_lines:
        f.write(line + '\n')
