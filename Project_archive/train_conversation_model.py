"""
FINAL train_conversation_model.py
With pad_token FIX + full logging.
"""

import argparse
import json
import os
from pathlib import Path
from typing import List, Dict

import torch
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    Trainer,
    TrainingArguments,
    DataCollatorForLanguageModeling,
)
from datasets import Dataset

SEPARATOR = "<|sep|>"

def load_pairs(path: str) -> List[Dict[str,str]]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [d for d in data if d.get("prompt") and d.get("response")]


def prepare_examples(pairs, tokenizer, max_length=256):
    examples = []
    for p in pairs:
        text = (
            tokenizer.bos_token + " " +
            p["prompt"].strip() + " " +
            SEPARATOR + " " +
            p["response"].strip() + " " +
            tokenizer.eos_token
        )
        examples.append(text)

    enc = tokenizer(
        examples,
        truncation=True,
        padding="max_length",
        max_length=max_length,
        return_tensors="pt"
    )

    input_ids = enc["input_ids"]
    attention = enc["attention_mask"]
    labels = input_ids.clone()

    # Mask prompt for loss
    sep_id = tokenizer.encode(SEPARATOR, add_special_tokens=False)
    if sep_id:
        sep_id = sep_id[0]
        for i, row in enumerate(input_ids):
            row_list = row.tolist()
            if sep_id in row_list:
                idx = row_list.index(sep_id)
                labels[i, :idx+1] = -100

    return Dataset.from_dict({
        "input_ids": input_ids.tolist(),
        "attention_mask": attention.tolist(),
        "labels": labels.tolist(),
    })


def main(args):
    print("===== TRAINING CONFIG =====")
    print("Data:", args.data)
    print("Output:", args.output_dir)
    print("Epochs:", args.num_train_epochs)
    print("Batch:", args.per_device_train_batch_size)
    print("============================")

    data_path = Path(args.data)
    assert data_path.exists(), f"DATA NOT FOUND: {data_path}"

    pairs = load_pairs(str(data_path))
    print("Loaded pairs:", len(pairs))

    model_name = args.model_name
    tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True)

    special = {}
    if SEPARATOR not in tokenizer.get_vocab():
        special["additional_special_tokens"] = [SEPARATOR]
    if tokenizer.pad_token is None:
        special["pad_token"] = tokenizer.eos_token  # FIX HERE
    if tokenizer.bos_token is None:
        special["bos_token"] = "<|bos|>"
    if tokenizer.eos_token is None:
        special["eos_token"] = "<|eos|>"

    if special:
        tokenizer.add_special_tokens(special)

    model = AutoModelForCausalLM.from_pretrained(model_name)
    model.resize_token_embeddings(len(tokenizer))

    print("Preparing dataset...")
    dataset = prepare_examples(pairs, tokenizer, max_length=args.max_length)

    # Split train/test
    splits = dataset.train_test_split(test_size=0.01)
    train_ds = splits["train"]
    eval_ds = splits["test"]

    print("Train size:", len(train_ds), "Eval size:", len(eval_ds))

    # Full logging
    log_file = os.path.join(args.output_dir, "train_full.log")

    training_args = TrainingArguments(
        output_dir=args.output_dir,
        overwrite_output_dir=True,
        logging_dir=args.output_dir,
        logging_strategy="steps",
        logging_steps=20,
        num_train_epochs=args.num_train_epochs,
        per_device_train_batch_size=args.per_device_train_batch_size,
        per_device_eval_batch_size=4,
        gradient_accumulation_steps=args.gradient_accumulation_steps,
        save_steps=500,
        save_total_limit=3,
        evaluation_strategy="no",
        fp16=torch.cuda.is_available(),
        learning_rate=args.learning_rate,
        weight_decay=0.01,
        report_to="none",
    )

    data_collator = DataCollatorForLanguageModeling(
        tokenizer=tokenizer, mlm=False
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        data_collator=data_collator,
    )

    print("===== START TRAINING =====")
    trainer.train()
    print("===== TRAINING DONE =====")

    trainer.save_model(args.output_dir)
    tokenizer.save_pretrained(args.output_dir)
    print("Saved model to:", args.output_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="cleaned_conversation_pairs_fixed.json")
    parser.add_argument("--output_dir", default="outputs/conv_dialo_small")
    parser.add_argument("--model_name", default="microsoft/DialoGPT-small")
    parser.add_argument("--num_train_epochs", type=int, default=1)
    parser.add_argument("--per_device_train_batch_size", type=int, default=1)
    parser.add_argument("--gradient_accumulation_steps", type=int, default=8)
    parser.add_argument("--learning_rate", type=float, default=5e-5)
    parser.add_argument("--max_length", type=int, default=256)
    parser.add_argument("--test_size", type=float, default=0.01)
    args = parser.parse_args()
    Path(args.output_dir).mkdir(parents=True, exist_ok=True)
    main(args)
