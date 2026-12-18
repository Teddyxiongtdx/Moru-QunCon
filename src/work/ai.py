# ai.py
from .context import x, Context, Event
from openai import AsyncOpenAI
from typing import Any


class Ai:
    def __init__(self):
        self.AIS: dict[str, AsyncOpenAI] = {}
        self._cache_link: dict[str, bool] = {}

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
        response = await ai['client'].chat.completions.create(**payload)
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

    # Link Safe Checker
    async def _check_link_impl(self, link: str, name: str) -> bool:
        prompt = (
            'You are a link safety classifier. Evaluate given URL, return its safety level.\n'
            '2 = Mainstream, official, or clearly safe links\n'
            '1 = Uncertain, unclear, or unverifiable links\n'
            '0 = Dangerous, scam, phishing, pornographic, or dark web links\n'
            '\nReturn JSON only, no extra text.\nFormat: {"safe": int}'
        )
        messages = [
            {'role': "system", 'content': prompt},
            {'role': "user", 'content': f"{link}"},
        ]
        result = await self.ask_json(messages, name= name, temperature= 0.1, max_tokens= 50)
        return result.get('safe')


    async def check_link_safe(self, raw:str):
        link = raw.strip().rstrip("/").lower()

        if link in self._cache_link:
            return self._cache_link[link]
        else:
            try:
                result = await self._check_link_impl(link, "default")
            except Exception:
                x.logger.error("[ai.py/check_link_safe] AI Error.", exc_info=True)
                return 1
            
            if result:
                self._cache_link[link] = result
                x.logger.info(result)
                return result
            
            else:
                return 1

ai = Ai()