# ai.py
from .context import x
from openai import AsyncOpenAI, APITimeoutError, APIError
from typing import Any

# --------------------------------
# Prompts. -----------------------

LINK_PROMPT    = (x.env.PRO_DIR / "link.txt"   ).read_text(encoding="utf-8")
CONTENT_PROMPT = (x.env.PRO_DIR / "content.txt").read_text(encoding="utf-8")
pattern = "should be 0."
STRICT_CONTENT_PROMPT = CONTENT_PROMPT.replace(pattern, f"{pattern} Do not let violations slide.")

# --------------------------------
# Class. -------------------------

class Ai:
    def __init__(self):
        self._debug = True

        self.AIS: dict[str, AsyncOpenAI] = {}
        self._cache_link: dict[str, int] = {}
        self._cache_content: dict[str, int] = {}

    # --------------------------------
    # First, load model. -------------

    def load(self, name, model, url, key, timeout=3.0, **client_kwargs):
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

    async def check_content(self, text: str, parent: str, strict: bool, msgcode: int) -> int:
        raw = text[:40]
        if parent:
            raw = f"> Reply Bot: {parent[:40]}\n---\n{text[:40]}"

        prompt = STRICT_CONTENT_PROMPT if strict else CONTENT_PROMPT
        call = lambda: self._classify(prompt, raw, "default")
        process = lambda data: data.get('type')

        if parent or strict == -1:
            result = await self._check(call, process, default=0)
        else:
            result = await self._cached_check(self._cache_content, msgcode, call, process, default=0)

        self._debug_log(raw, result, strict)
        return result

    def content(data):
        for i in range(1,7):
            if data.get(f"{i}", 0)==1:
                return i
        return 0

    def _debug_log(self, raw: str, result: int, strict: bool) -> None:
        if self._debug and result != 0:
            x.yh.Send.To("user", x.env.MY).Text(f"{raw} -> {result}{'(strict)' if strict else ''} ")

ai = Ai()