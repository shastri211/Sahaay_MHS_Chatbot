"""
train_emotion_model.py

Train a lightweight Keras emotion / intent classifier using cleaned_emotion_data.json
Input file (default): cleaned_emotion_data.json  (one JSON record per line OR array)
Output:
 - saved Keras model -> emotion_model.h5
 - saved tokenizer -> tokenizer.pkl
 - saved label encoder -> label_encoder.pkl

Usage:
  python train_emotion_model.py --data cleaned_emotion_data.json --out emotion_model.h5
"""

import argparse
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
import re
import pickle

from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from tensorflow.keras.preprocessing.text import Tokenizer
from tensorflow.keras.preprocessing.sequence import pad_sequences
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import Embedding, Bidirectional, LSTM, Dense, Dropout
from tensorflow.keras.callbacks import ModelCheckpoint, EarlyStopping

def load_json_lines(path):
    # Try reading as newline-delimited JSON. If that fails, try normal JSON array.
    try:
        df = pd.read_json(path, lines=True)
    except ValueError:
        df = pd.read_json(path)
    return df

def simple_clean(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = re.sub(r"\s+", " ", s).strip()
    return s

def build_model(vocab_size, maxlen, n_classes, embedding_dim=128):
    model = Sequential([
        Embedding(input_dim=vocab_size, output_dim=embedding_dim, input_length=maxlen),
        Bidirectional(LSTM(128, return_sequences=False)),
        Dropout(0.3),
        Dense(64, activation="relu"),
        Dropout(0.2),
        Dense(n_classes, activation="softmax")
    ])
    model.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return model

def main(args):
    data_path = Path(args.data)
    assert data_path.exists(), f"Data file not found: {data_path}"

    print("Loading data...")
    df = load_json_lines(str(data_path))
    # Expect columns 'statement' and 'status' or similar
    # If your file uses different keys, adjust here:
    if "statement" in df.columns and "status" in df.columns:
        texts = df["statement"].astype(str).apply(simple_clean).tolist()
        labels = df["status"].astype(str).tolist()
    else:
        # Attempt to auto-detect common keys
        possible_text_cols = [c for c in df.columns if "text" in c.lower() or "statement" in c.lower() or "sent" in c.lower()]
        possible_label_cols = [c for c in df.columns if "status" in c.lower() or "label" in c.lower() or "emotion" in c.lower()]
        if not possible_text_cols or not possible_label_cols:
            raise RuntimeError(f"Could not find expected columns in {data_path}. Found columns: {df.columns.tolist()}")
        texts = df[possible_text_cols[0]].astype(str).apply(simple_clean).tolist()
        labels = df[possible_label_cols[0]].astype(str).tolist()

    print(f"Loaded {len(texts)} examples.")

    # Encode labels
    le = LabelEncoder()
    labels_encoded = le.fit_transform(labels)
    n_classes = len(le.classes_)
    print("Detected classes:", le.classes_)

    # Train/val split
    X_train, X_val, y_train, y_val = train_test_split(texts, labels_encoded, test_size=0.15, random_state=42, stratify=labels_encoded)

    # Tokenize
    tokenizer = Tokenizer(num_words=args.max_words, oov_token="<OOV>")
    tokenizer.fit_on_texts(X_train)
    vocab_size = min(args.max_words, len(tokenizer.word_index) + 1)
    print("Vocab size:", vocab_size)

    X_train_seq = tokenizer.texts_to_sequences(X_train)
    X_val_seq = tokenizer.texts_to_sequences(X_val)

    maxlen = args.maxlen
    X_train_pad = pad_sequences(X_train_seq, maxlen=maxlen, padding="post", truncating="post")
    X_val_pad = pad_sequences(X_val_seq, maxlen=maxlen, padding="post", truncating="post")

    # Build model
    model = build_model(vocab_size=vocab_size, maxlen=maxlen, n_classes=n_classes, embedding_dim=args.embedding_dim)
    model.summary()

    # Callbacks
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = out_dir / args.out
    cb_ckpt = ModelCheckpoint(str(checkpoint_path), monitor="val_accuracy", save_best_only=True, save_weights_only=False)
    cb_es = EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True)

    # Train
    history = model.fit(
        X_train_pad, np.array(y_train),
        validation_data=(X_val_pad, np.array(y_val)),
        epochs=args.epochs,
        batch_size=args.batch_size,
        callbacks=[cb_ckpt, cb_es],
        verbose=1
    )

    # Save tokenizer and label encoder
    with open(out_dir / "tokenizer.pkl", "wb") as f:
        pickle.dump(tokenizer, f)
    with open(out_dir / "label_encoder.pkl", "wb") as f:
        pickle.dump(le, f)

    print(f"Training complete. Model saved to: {checkpoint_path}")
    print(f"Tokenizer and label encoder saved to: {out_dir}")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="cleaned_emotion_data.json", help="Path to cleaned emotion JSON (lines or array)")
    p.add_argument("--out", default="emotion_model.h5", help="Output model filename (saved in output_dir)")
    p.add_argument("--output_dir", default="outputs_emotion", help="Directory to save model and artifacts")
    p.add_argument("--epochs", type=int, default=10)
    p.add_argument("--batch_size", type=int, default=64)
    p.add_argument("--max_words", type=int, default=20000)
    p.add_argument("--maxlen", type=int, default=80)
    p.add_argument("--embedding_dim", type=int, default=128)
    args = p.parse_args()
    main(args)
