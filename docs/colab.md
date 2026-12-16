# Running GPU experiments on Colab

Full-corpus embedding and reranking run on Colab (CLAUDE.md). Code and data come from GitHub,
embeddings are cached on Google Drive, and only `results/` comes back to the repo.

**Quickest:** open [`docs/colab_runner.ipynb` in Colab](https://colab.research.google.com/github/0xkhingx/9lawRAG/blob/master/docs/colab_runner.ipynb),
set Runtime → Change runtime type → T4 GPU, and Run all. It runs the cells below and downloads `results.zip`.
While the repo is private: open it via File → Open notebook → GitHub → tick "Include private repos"
(authorises Colab), and add a GitHub token as the Colab Secret `GITHUB_TOKEN` so the clone cell can fetch the code.

By hand:

1. Push local commits first (`git push`): Colab clones from GitHub.
2. New notebook, Runtime → Change runtime type → T4 GPU. Then run these cells:

```python
from google.colab import drive
drive.mount("/content/drive")
```

```bash
!git clone https://github.com/0xkhingx/9lawRAG.git && cd 9lawRAG && pip install -q -e . sentence-transformers
```

```bash
%cd /content/9lawRAG
!python experiments/bm25_baseline.py --stopwords --name bm25_stopwords
!for m in BAAI/bge-small-en-v1.5 BAAI/bge-base-en-v1.5 intfloat/e5-base-v2; do \
   python experiments/dense_retrieval.py --model $m --cache-dir /content/drive/MyDrive/9lawrag/embeddings && \
   python experiments/dense_retrieval.py --model $m --hybrid --cache-dir /content/drive/MyDrive/9lawrag/embeddings; \
 done
```

The first command of each pair embeds the corpus and caches it on Drive; the `--hybrid` run reuses it.
Check the printed `device` says `cuda` and note `n_truncated_chunks` (chunks longer than the model's
`max_seq_length`, which lose their tail).

3. Bring the results back. Either download `results/` (Files pane → right-click → Download) and copy it
   into the local repo, or commit from Colab with a GitHub token:

```bash
!cd /content/9lawRAG && git add results && git -c user.name="<you>" -c user.email="<you>" commit -m "Dense/hybrid dev results (Colab)" && git push https://<token>@github.com/0xkhingx/9lawRAG.git master
```

Dev split only. `--split test --final` is for the final reported numbers, once, at the end of Phase 3.
