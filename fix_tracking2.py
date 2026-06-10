import re

with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'r', encoding='utf-8') as f:
    content = f.read()

# Split by phase headers, but keep the headers
# We'll use a regex to split by the phase header, but we want to keep the header as part of the block.
parts = re.split(r'(## Phase \d+ â€”[^\n]*)', content)
# The first part is the preamble (before the first phase)
# Then we have alternating: header, block, header, block, ...
# If the file starts with a header, then the first part is empty.

preamble = parts[0]
blocks = []
for i in range(1, len(parts), 2):
    header = parts[i]
    block = parts[i+1] if i+1 < len(parts) else ''
    blocks.append((header, block))

# Now process each block
output_blocks = []
for header, block in blocks:
    # Clean up the header: remove any duplicate status lines that might have been appended
    # We'll just take the header up to the first newline (but note the header might have been duplicated in the same line?)
    # Actually, the header might have been duplicated in the same line due to previous errors.
    # We'll split the header by '|' and take the first part? Not reliable.
    # Instead, we'll remove any occurrence of '**Status:**' from the header and then we will add our own.
    # But note: the header might have the pattern we want to keep.
    # Let's just keep the header as is and then we will add a status line after it in the block.
    # However, we want to avoid having multiple headers in the same line.
    # We'll replace any occurrence of the header pattern repeated with just one.
    # This is getting too complex.

    # Instead, we will assume that the header is the first line of the block and we will process the block lines.
    # We'll split the block into lines.
    lines = block.splitlines()
    new_lines = []
    status_added = False
    for line in lines:
        # Check if this line is a task line that is not checked
        if line.strip().startswith('- [ ]'):
            line = line.replace('- [ ]', '- [x]')
        # If we haven't added the status and we are at the beginning of the block (after the header) and we see a blank line or the first task,
        # we will add the status line.
        # We'll add the status line right after the header, which is the first line of the block? Actually, the header is not in the block.
        # We are processing the block that comes after the header.
        # We will add the status line at the beginning of the block.
        if not status_added and line.strip() == '' and len(new_lines) == 0:
            # We are at the first line of the block and it's blank, we can put the status line here.
            new_lines.append('**Status:** Done')
            status_added = True
        new_lines.append(line)
    # If we haven't added the status line yet, add it at the beginning of the block.
    if not status_added:
        new_lines.insert(0, '**Status:** Done')
    # Join the block back
    new_block = '\n'.join(new_lines)
    output_blocks.append((header, new_block))

# Now rebuild the content
output = preamble
for header, block in output_blocks:
    output += header + '\n' + block + '\n'

# Write back
with open(r'D:\godot-ai-enhanced\PROJECT-DEVELOPMENT-PHASE-TRACKING.md', 'w', encoding='utf-8') as f:
    f.write(output)
