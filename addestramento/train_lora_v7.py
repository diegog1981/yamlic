"""Addestramento LoRA v7 di Qwen2.5-Coder 0.5B o 1.5B con Unsloth (stesso metodo del v6, dati nel formato di oggi).
Uso: python train_lora_v7.py 1.5b      (circa 2-3 ore su GPU 24 GB)
     python train_lora_v7.py 0.5b      (circa 1 ora)
Opzioni: python train_lora_v7.py <taglia> [epoche] [rango]   default: 1.5b -> 2 epoche, rango 64; 0.5b -> 3 epoche, rango 64
Servono nella stessa cartella: train_v7.jsonl
Risultato: gguf_<taglia>/ con il modello Q4_K_M per llama.cpp, lora_<taglia>/ con l'adattatore."""
import sys
from unsloth import FastLanguageModel
from unsloth.chat_templates import train_on_responses_only
from datasets import load_dataset
from trl import SFTTrainer, SFTConfig

TAGLIA = sys.argv[1] if len(sys.argv) > 1 else "1.5b"
EPOCHE = int(sys.argv[2]) if len(sys.argv) > 2 else {"0.5b": 3, "1.5b": 2}[TAGLIA]
RANGO = int(sys.argv[3]) if len(sys.argv) > 3 else 64
BASE = "unsloth/Qwen2.5-Coder-%s-Instruct" % {"0.5b": "0.5B", "1.5b": "1.5B"}[TAGLIA]
BS, GA = {"0.5b": (16, 1), "1.5b": (8, 2)}[TAGLIA]

model, tok = FastLanguageModel.from_pretrained(BASE, max_seq_length=2048, load_in_4bit=False)
model = FastLanguageModel.get_peft_model(
    model, r=RANGO, lora_alpha=RANGO * 2, lora_dropout=0,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    use_gradient_checkpointing="unsloth", random_state=7)

ds = load_dataset("json", data_files="train_v7.jsonl")["train"].shuffle(seed=7)
ds = ds.map(lambda r: {"text": tok.apply_chat_template(r["messages"], tokenize=False, add_generation_prompt=False)})

trainer = SFTTrainer(
    model=model, tokenizer=tok, train_dataset=ds,
    args=SFTConfig(dataset_text_field="text", max_seq_length=2048, per_device_train_batch_size=BS,
                   gradient_accumulation_steps=GA, num_train_epochs=EPOCHE, learning_rate=2e-4 if TAGLIA == "1.5b" else 3e-4,
                   warmup_ratio=0.03, lr_scheduler_type="cosine", logging_steps=25, weight_decay=0.01,
                   optim="adamw_8bit", output_dir="out", save_strategy="no", report_to="none", seed=7))
trainer = train_on_responses_only(trainer, instruction_part="<|im_start|>user\n", response_part="<|im_start|>assistant\n")
trainer.train()

model.save_pretrained("lora_" + TAGLIA)
tok.save_pretrained("lora_" + TAGLIA)
model.save_pretrained_gguf("gguf_" + TAGLIA, tok, quantization_method="q4_k_m")
print("Fatto: modello in ./gguf_" + TAGLIA + "  (rinominalo yamlic-v7-" + TAGLIA + ".gguf)")
