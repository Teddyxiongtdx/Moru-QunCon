# ai.py
from .context import x
from openai import AsyncOpenAI, APITimeoutError, APIError
from typing import Any

import os, json, asyncio
import faiss, numpy as np

# --------------------------------
# Prompts. -----------------------

LINK_PROMPT    = (x.env.PRO_DIR /"link.txt"   ).read_text(encoding="utf-8")
CONTENT_PROMPT = (x.env.PRO_DIR /"content.txt").read_text(encoding="utf-8")

# --------------------------------
# Class Sentence. ----------------

class SentenceSearcher:
    def __init__(self, model_name= x.env.PRO_DIR /"bge-small-zh"):
        self.model = None
        self.model_name = model_name
        self.sentences = []
        self.labels = []
        self.index_eq = None
        self.index_ne = None
        self.map_eq = None
        self.map_ne = None
        self.finish_init = False

    async def abuild(self, table):
        if not table:
            return
        
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(self.model_name)
        self.sentences = [s for s, _ in table]
        self.labels    = [int(l) for _, l in table]

        embs = await asyncio.to_thread(
            self.model.encode, 
            self.sentences,
            convert_to_tensor= False,
            normalize_embeddings= True,
            batch_size=64,
        )
        embs = np.asarray(embs, dtype='float32')
        dim = embs.shape[1]

        eq_idx = [i for i, l in enumerate(self.labels) if l == 0]
        ne_idx = [i for i, l in enumerate(self.labels) if l != 0]

        self.map_eq = np.array(eq_idx, dtype='int64')
        self.map_ne = np.array(ne_idx, dtype='int64')

        def _build_index(idx_list):
            idx = faiss.IndexFlatIP(dim)
            if idx_list:
                v = embs[idx_list].copy()
                faiss.normalize_L2(v)
                idx.add(v)
            return idx

        self.index_eq, self.index_ne = await asyncio.gather(
            asyncio.to_thread(_build_index, eq_idx),
            asyncio.to_thread(_build_index, ne_idx),
        )
        self.finish_init = True

    def _search_one(self, q_emb, index, mapping, k) -> list:
        n = index.ntotal
        if n == 0 or k <= 0:
            return []
        k = min(k, n)
        scores, inds = index.search(q_emb, k)
        out = []
        for s, i in zip(scores[0], inds[0]):
            if i < 0:
                continue
            orig = int(mapping[i])
            out.append({
                'index':    orig,
                'sentence': self.sentences[orig],
                'label':    self.labels[orig],
                'score':    float(s),
            })
        return out

    async def asearch(self, query, equal=2, diff=1) -> list:
        if not self.finish_init:
            return []
        
        q_emb = await asyncio.to_thread(
            self.model.encode, [query],
            convert_to_tensor=False, normalize_embeddings=True,
        )
        q_emb = np.asarray(q_emb, dtype='float32')
        faiss.normalize_L2(q_emb)

        eq_results = self._search_one(q_emb, self.index_eq, self.map_eq, equal)
        ne_results = self._search_one(q_emb, self.index_ne, self.map_ne, diff)
        return eq_results + ne_results

# --------------------------------
# Class OpenAi. ------------------

class Ai:
    def __init__(self):
        self._debug = True
        self.s:SentenceSearcher = SentenceSearcher()

        self.AIS: dict[str, AsyncOpenAI] = {}
        self._cache_link: dict[str, int] = {}
        self._cache_content: dict[str, int] = {}

    async def start_s(self):
        with (x.env.PRO_DIR / "table.csv").open("r", encoding="utf-8") as f:
            table = list(x.csv.reader(f))

        if table:
            await self.s.abuild(table)

    # --------------------------------
    # First, load model. -------------

    def load(self, name, model, url, key, timeout= 3.0, **client_kwargs):
        client = AsyncOpenAI(
            base_url=url,
            api_key=key,
            timeout=timeout,
            **client_kwargs,
        )
        self.AIS[name] = {'model': model, 'client': client}

    # --------------------------------
    # Second, Ask. -------------------

    async def ask(self, messages:list[dict], name:str, **kwargs:Any):
        if name not in self.AIS:
            raise ValueError(f"Model {name} not found. Use load() first.")
        ai = self.AIS[name]

        payload = {
            "model": ai['model'],
            "messages": messages,
            **kwargs,
        }
        try:
            response = await ai['client'].chat.completions.create(**payload)
        except APITimeoutError as e:
            x.logger.warning(f"[ai] 请求超时 name={name} msg={e}")
            raise
        except APIError as e:
            x.logger.error(f"[ai] API 错误 name={name} msg={e}")
            raise
        return response.choices[0].message.content


    async def ask_json(self, messages:list[dict], name:str, **kwargs:Any):
        kwargs.setdefault('extra_body', {'thinking': {'type': "disabled"}})
        kwargs.setdefault('response_format', {'type': "json_object"})
        ai_reply = await self.ask(messages, name, **kwargs)
        try:
            return x.json.loads(ai_reply)
        except x.json.JSONDecodeError as e:
            raise ValueError(f"Failed to load json response: {ai_reply!r}") from e

    # --------------------------------
    # Third, Use ask. ----------------

    async def _classify(self, prompt:str, content:str, name:str):
        messages = [
            {'role': "system", 'content': prompt},
            {'role': "user", 'content': content},
        ]
        return await self.ask_json(messages, name= name, temperature= 0.1, max_tokens= 50)
    

    async def _check(self, call, process, default= None):
        try:
            resp = await call()
            result = process(resp)
        except APITimeoutError:
            return default
        except APIError:
            return default
        except ValueError as e:
            msg = str(e)
            if "high risk" in msg.lower() or "rejected" in msg.lower():
                return None
            else:
                return default
        except Exception:
            x.logger.error("[ai.py] AI Error.", exc_info=True)
            return default

        if result is None:
            return default
        else:
            return result


    async def _cached_check(self, cache:dict, key:str, call, process, default):
        if key in cache:
            return cache[key]

        result = await self._check(call, process, default)

        cache[key] = result
        x.logger.info(result)
        return result


    async def check_link_safe(self, raw:str):
        link = raw.strip().rstrip("/").lower()
        return await self._cached_check(
            self._cache_link,
            link,
            lambda: self._classify(LINK_PROMPT, link, "default"),
            lambda data: data.get('safe'),
            default= 1,
        )

    async def check_content(self, text:str, parent:str, strict:bool, msgcode:int) -> int:
        raw = text[:40]
        if parent:
            raw = f"> Reply Bot: {parent[:40]}\n---\n{text[:40]}"

        # First, Model A
        prompt, best = await self._premodel(text, strict)

        # Second, LLM
        call = lambda: self._classify(prompt, raw, "default")
        process = lambda data: data.get('type')
        if parent or strict:
            result = await self._check(call, process, default=0)
        else:
            result = await self._cached_check(self._cache_content, msgcode, call, process, default=0)
        self._debug_log(raw, result, strict)

        # Result
        if result is None:
            result = best
        if result is None:
            result = 0
        return result

    async def _premodel(self, text, strict):
        if strict:
            resp = await self.s.asearch(text, equal=1, diff=2)
        else:
            resp = await self.s.asearch(text, equal=2, diff=1)
        x.logger.info(resp)

        prompt = CONTENT_PROMPT
        if not resp:
            return prompt, None

        prompt += "\n\nExamples:"
        best = max(resp, key=lambda d: d['score'])
        for data in resp:
            prompt += f"\n  {data['sentence']} -> {json.dumps({'type': data['label']})}"
        return prompt, best['label']
    

    def _debug_log(self, raw: str, result: int, strict: bool) -> None:
        if self._debug and result != 0:
            x.yh.Send.To("user", x.env.MY).Text(f"{raw} -> {result}{'(strict)' if strict else ''} ")

ai = Ai()