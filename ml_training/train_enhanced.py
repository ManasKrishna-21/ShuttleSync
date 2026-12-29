import os
import glob
import json
import kagglehub
import numpy as np
import tensorflow as tf
from tensorflow.keras import layers, models
try:
    import librosa
    from tqdm import tqdm
except ImportError:
    print("Please install requirements: pip install librosa numpy tqdm tensorflow kagglehub")
    exit(1)

# Config
SAMPLE_RATE = 22050
DURATION = 5
TARGET_SHAPE = (128, 128)
MODEL_OUT = os.path.join(os.path.dirname(__file__), "..", "models", "emergency_detector.h5")
CLASSES_OUT = os.path.join(os.path.dirname(__file__), "..", "models", "classes.json")

def load_audio(path):
    try:
        y, _ = librosa.load(path, sr=SAMPLE_RATE, mono=True)
        target_len = SAMPLE_RATE * DURATION
        if len(y) < target_len:
            y = np.pad(y, (0, target_len - len(y)))
        else:
            y = y[:target_len]
        mel = librosa.feature.melspectrogram(y=y, sr=SAMPLE_RATE, n_mels=TARGET_SHAPE[0])
        mel_db = np.array(librosa.power_to_db(mel, ref=np.max))
        
        # Help type checker know mel_db is a 2D array
        assert len(mel_db.shape) >= 2
        
        if mel_db.shape[1] >= TARGET_SHAPE[1]:
            mel_db = mel_db[:, :TARGET_SHAPE[1]]
        else:
            pad = TARGET_SHAPE[1] - mel_db.shape[1]
            mel_db = np.pad(mel_db, ((0, 0), (0, pad)))
        min_v, max_v = mel_db.min(), mel_db.max()
        if max_v > min_v:
            mel_db = (mel_db - min_v) / (max_v - min_v)
        return mel_db.astype(np.float32)[..., np.newaxis]
    except:
        return None

def main():
    print("1. Loading local dataset...")
    base_path = str(r"C:\Users\Anushri\Downloads\archive (4)")
    if not os.path.exists(base_path):
        print(f"Directory {base_path} not found.")
        return
            
    print(f"Dataset found at: {base_path}")

    # Discover classes
    current_path = base_path
    classes = [d for d in os.listdir(current_path) if os.path.isdir(os.path.join(current_path, d))]
    if not classes:
        # Check if there is a subfolder with classes
        for root, dirs, files in os.walk(current_path):
            if dirs:
                current_path = root
                classes = dirs
                break
    
    classes = sorted(classes)
    print(f"Found classes: {classes}")
    
    with open(CLASSES_OUT, 'w') as f:
        json.dump(classes, f)
        
    X, y = [], []
    for i, cls in enumerate(classes):
        cls_dir = os.path.join(current_path, cls)
        # Handle multiple nested folders if any
        audio_files = glob.glob(os.path.join(cls_dir, "**", "*.wav"), recursive=True) + \
                      glob.glob(os.path.join(cls_dir, "**", "*.mp3"), recursive=True)
        print(f"Processing {len(audio_files)} files for class '{cls}'...")
        for fpath in tqdm(audio_files):
            feat = load_audio(fpath)
            if feat is not None:
                X.append(feat)
                y.append(i)
                
    if not X:
        print("No audio files processed.")
        return

    X = np.array(X)
    y = np.array(y)
    
    # Shuffle
    idx = np.random.permutation(len(X))
    X, y = X[idx], y[idx]
    
    print("2. Building model...")
    model = models.Sequential([
        layers.InputLayer(input_shape=(128, 128, 1)),
        layers.Conv2D(32, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Conv2D(64, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Conv2D(128, (3, 3), activation='relu'),
        layers.MaxPooling2D((2, 2)),
        layers.Flatten(),
        layers.Dense(128, activation='relu'),
        layers.Dropout(0.5),
        layers.Dense(len(classes), activation='softmax')
    ])
    
    model.compile(optimizer='adam', loss='sparse_categorical_crossentropy', metrics=['accuracy'])
    
    print("3. Training model...")
    model.fit(X, y, epochs=15, batch_size=32, validation_split=0.2)
    
    model.save(MODEL_OUT)
    print(f"Enhanced SOS model saved to {MODEL_OUT} with classes {classes}.")
    
if __name__ == "__main__":
    main()
