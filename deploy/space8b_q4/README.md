---
title: aemon-8b at 4 bits
emoji: 👁️
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 7860
suggested_hardware: l4x1
pinned: true
license: cc-by-nc-4.0
short_description: The strategy agent in one 5 GB file, twice as fast
---

# aemon-8b at 4 bits

*weigh what is known. test what is not.*

The same strategy-investigation agent as the [full-precision demo](https://huggingface.co/spaces/HatemSaadallah/aemon-8b),
merged and quantized to one 5.1 GB file ([two-eyed-ravens/aemon-8b-GGUF](https://huggingface.co/two-eyed-ravens/aemon-8b-GGUF)):
twice as many investigations per GPU hour as full precision, about $0.019 each, on a smaller GPU. On twelve unseen
companies it keeps 93% of the full model's score and leads the prompted 8B by +0.58. It is Aya Expanse 8B with adapter A,
working through a fixed investigation process over a dossier of public sources: frame the decision, state rival
theories, weigh quoted evidence for and against each, design a test, take a position and revise on new evidence.
Every quote is checked word for word against its source.

- **Sign-in.** Pick any username: a new one opens a new account, and the same one brings you back to it. There is no
  password, so a username is not private.
- **Speed.** This Space runs on one GPU and sleeps when idle; the first visit after a pause takes a few minutes to wake.
  An investigation stops after 45 steps, the budget of the evaluated runs.
- **What runs.** The 4-bit configuration judged on Stage 2's test set 3: adapter A merged into the base and quantized
  to Q4_K_M, the compact prompt and the six decoding guards, served with llama.cpp. On the twelve held-out companies it
  scores 1.59 against 1.71 for full precision and 1.01 for the same model prompted.

Built for the Lexsi AI Hackathon, Track 3 (Agentic Fine-Tuning), by Team Two-eyed Ravens.
Code: [github.com/Two-Eyed-Ravens/aemon](https://github.com/Two-Eyed-Ravens/aemon).
