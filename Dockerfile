# Container for the Grammar Error Correction app (CPU only).
# Used for the Hugging Face Space deployment; also runs anywhere Docker runs:
#   docker build -t gec . && docker run -p 7860:7860 gec
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860 \
    HF_HOME=/home/user/.cache/huggingface

RUN useradd -m -u 1000 user
WORKDIR /home/user/app

# CPU-only torch keeps the image small (no CUDA wheels).
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt gunicorn

COPY --chown=user app.py ./
COPY --chown=user gec ./gec
COPY --chown=user templates ./templates
COPY --chown=user static ./static

USER user
# Download the pretrained T5 weights at build time so start-up is fast.
RUN python -c "from transformers import AutoModelForSeq2SeqLM, AutoTokenizer; n='vennify/t5-base-grammar-correction'; AutoTokenizer.from_pretrained(n); AutoModelForSeq2SeqLM.from_pretrained(n)"

EXPOSE 7860
CMD gunicorn app:app --bind 0.0.0.0:${PORT} --workers 1 --threads 2 --timeout 180
