import os
import re
import glob

def fix_file(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Replace `-> "Optional[Type]":` -> `-> "Type":`
    # Replace `-> "Optional[dict]":` -> `-> "dict":` 
    # Or just replace ` | None` with `` in function definitions.
    
    # Let's just remove ` | None` from the code
    # e.g., `"Optional[sqlite3.Row]":` to `sqlite3.Row:`
    # `"Optional[dict]"` to `dict`
    # `"Optional[str]"` to `str`
    # `"Optional[int]"` to `int`
    # `"Optional[float]"` to `float`
    # `"Optional[np.ndarray]"` to `np.ndarray`
    new_content = re.sub(r'([A-Za-z0-9_.]+(?:\[[^\]]*\])?)\s*\|\s*None', r'"Optional[\1]"', content)

    if content != new_content:
        print(f"Fixed {filepath}")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)

if __name__ == '__main__':
    base_dir = r"c:\Users\Anushri\OneDrive\Desktop\ShuttleSync\bus_tracking_system"
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            if file.endswith('.py'):
                fix_file(os.path.join(root, file))
