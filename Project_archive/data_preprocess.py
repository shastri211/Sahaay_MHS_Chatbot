"""
data_preprocess.py  (UPDATED)
Robust preprocessing for:
 - Combined Data.csv  -> cleaned_emotion_data.json
 - train.csv          -> cleaned_conversation_pairs.json

Improved parsing handles JSON-like, Python-literal, and messy quote formats.
"""

import pandas as pd
import json
import re
import ast
from pathlib import Path

combined_path = "Combined Data.csv"
train_path = "train.csv"
output_emotion = "cleaned_emotion_data.json"
output_dialogue = "cleaned_conversation_pairs.json"

def clean_text(text: str) -> str:
    text = re.sub(r"[\r\n\t]+", " ", str(text))
    text = re.sub(r"[^A-Za-z0-9\s,.!?\'\"-:;()—?]", " ", text)  # keep some punctuation
    text = re.sub(r"\s+", " ", text).strip()
    return text

def parse_conversation(raw_text: str):
    """
    Return list of tuples (speaker, message) e.g. [('human','hi'), ('gpt','hello')]
    Tries multiple strategies (json, ast.literal_eval, multiple regexes).
    """
    text = "" if raw_text is None else str(raw_text).strip()

    # 1) Try JSON decode if it's valid JSON
    try:
        obj = json.loads(text)
        if isinstance(obj, list):
            pairs = []
            for d in obj:
                if isinstance(d, dict):
                    frm = d.get("from") or d.get("speaker") or d.get("role")
                    val = d.get("value") or d.get("text") or d.get("utterance")
                    if frm and val:
                        pairs.append((str(frm).strip(), str(val).strip()))
            if pairs:
                return pairs
    except Exception:
        pass

    # 2) Try Python literal (ast) — handles single-quoted Python lists/dicts
    try:
        obj = ast.literal_eval(text)
        if isinstance(obj, list):
            pairs = []
            for d in obj:
                if isinstance(d, dict):
                    frm = d.get("from") or d.get("speaker") or d.get("role")
                    val = d.get("value") or d.get("text") or d.get("utterance")
                    if frm and val:
                        pairs.append((str(frm).strip(), str(val).strip()))
            if pairs:
                return pairs
    except Exception:
        pass

    # 3) Flexible regex (single quotes, double quotes, multiline values)
    # Pattern captures repeated "'from': 'X', 'value': "Y"" (Y can contain quotes/newlines)
    patt1 = re.compile(
        r"'from'\s*:\s*'(?P<from>[^']+)'\s*,\s*'value'\s*:\s*(?P<quote>\"|')(?P<val>.*?)(?P=quote)",
        re.DOTALL | re.IGNORECASE
    )
    matches = patt1.finditer(text)
    pairs = []
    for m in matches:
        frm = m.group("from").strip()
        val = m.group("val").strip()
        pairs.append((frm, val))
    if pairs:
        return pairs

    # 4) Double-quoted keys/values pattern: "from": "X", "value": "Y"
    patt2 = re.compile(
        r'"from"\s*:\s*"(?P<from>[^"]+)"\s*,\s*"value"\s*:\s*"(?P<val>.*?)"',
        re.DOTALL | re.IGNORECASE
    )
    matches = patt2.finditer(text)
    pairs = []
    for m in matches:
        pairs.append((m.group("from").strip(), m.group("val").strip()))
    if pairs:
        return pairs

    # 5) Very permissive fallback: find segments like { ... } and try to parse each as ast
    # This helps with rows that contain multiple dicts concatenated without a list.
    dict_like = re.findall(r"\{[^{}]+\}", text, flags=re.DOTALL)
    pairs = []
    for block in dict_like:
        try:
            d = ast.literal_eval(block)
            if isinstance(d, dict):
                frm = d.get("from") or d.get("speaker") or d.get("role")
                val = d.get("value") or d.get("text") or d.get("utterance")
                if frm and val:
                    pairs.append((str(frm).strip(), str(val).strip()))
        except Exception:
            # try regex within the block
            m = re.search(r"'from'\s*:\s*'([^']+)'", block)
            v = re.search(r"'value'\s*:\s*(?:\"|')(.+?)(?:\"|')", block, flags=re.DOTALL)
            if m and v:
                pairs.append((m.group(1).strip(), v.group(1).strip()))
    if pairs:
        return pairs

    # nothing matched
    return []

def preprocess_combined():
    print("🧹 Cleaning Combined Data.csv ...")
    df = pd.read_csv(combined_path, encoding='utf-8', engine='python')
    df.dropna(subset=["statement", "status"], inplace=True)
    df.drop_duplicates(subset=["statement"], inplace=True)
    df["status"] = df["status"].astype(str).str.strip().str.lower()
    df["statement"] = df["statement"].apply(clean_text)
    df.to_json(output_emotion, orient="records", lines=True, force_ascii=False)
    print(f"✅ Saved {len(df)} emotion records → {output_emotion}")

def preprocess_train():
    print("🧹 Cleaning train.csv (dialogues) ...")
    df = pd.read_csv(train_path, encoding='utf-8', engine='python')
    df.dropna(subset=["conversations"], inplace=True)
    df.drop_duplicates(subset=["conversations"], inplace=True)
    # parse
    df["parsed"] = df["conversations"].apply(parse_conversation)

    pairs = []
    for idx, conv in enumerate(df["parsed"]):
        if not conv:
            continue
        # conv is list of (speaker, text)
        for i in range(len(conv) - 1):
            a = conv[i]
            b = conv[i + 1]
            # prefer human -> gpt pairs
            if a[0].lower().startswith("human") and b[0].lower().startswith("gpt"):
                prompt = clean_text(a[1])
                resp = clean_text(b[1])
                if prompt and resp:
                    pairs.append({"prompt": prompt, "response": resp})

    # save and print some diagnostics
    with open(output_dialogue, "w", encoding="utf-8") as f:
        json.dump(pairs, f, ensure_ascii=False, indent=2)

    print(f"✅ Saved {len(pairs)} dialogue pairs → {output_dialogue}")
    if len(pairs) > 0:
        print("\nSample pairs (first 5):")
        for p in pairs[:5]:
            print("  PROMPT:", p["prompt"][:120])
            print("  RESP:  ", p["response"][:120])
            print("----")

def main():
    print("\n=== 🧠 DATA PREPROCESSOR (robust) STARTED ===\n")
    if not Path(combined_path).exists() or not Path(train_path).exists():
        print("❌ Please place Combined Data.csv and train.csv in this same folder.")
        return
    preprocess_combined()
    preprocess_train()
    print("\n🎉 Done! Both cleaned JSON files are ready.\n")

if __name__ == "__main__":
    main()
