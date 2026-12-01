import kagglehub
import os

print("Downloading dataset...")
path = kagglehub.dataset_download("afisarsy/enhanced-audio-of-accident-and-crime-detection")
print(f"Dataset path: {path}")

# List first level directories
dirs = [d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))]
print(f"Directories: {dirs}")
for d in dirs:
    subpath = os.path.join(path, d)
    files = os.listdir(subpath)
    print(f"  {d}/ has {len(files)} files. (e.g. {files[:3]})")
