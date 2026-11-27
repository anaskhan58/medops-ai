import hashlib
import math
import re

from app.llm.base import ChatMessage, LLMProvider

_TOKEN = re.compile(r"[a-z0-9]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_PASSAGE = re.compile(r"^\[(\d+)\][^\n]*\n(.*?)(?=^\[\d+\]|</context>)", re.MULTILINE | re.DOTALL)

# Very common words carry no topic signal; dropping them keeps unrelated texts apart.
STOPWORDS = frozenset(
    """a an the and or but if of to in on at by for with from as is are was were be been being
    do does did can could should would will shall may might must i me my we our you your he
    she it they them their this that these those what which who whom when where why how
    there here not no yes so than then too very just about into over under again any all
    each some such own same other more most only also have has had get got please""".split()
)


def content_tokens(text: str) -> list[str]:
    """Lowercase word tokens without stopwords, with a crude plural strip."""
    tokens = []
    for tok in _TOKEN.findall(text.lower()):
        if tok in STOPWORDS:
            continue
        if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        tokens.append(tok)
    return tokens


class MockLLMProvider(LLMProvider):
    """Deterministic, offline provider for tests and demos without API costs.

    - embed(): feature hashing of content words into a fixed-size, L2-normalised
      vector. Lexical only: shared words -> similar vectors; synonyms are NOT similar.
    - complete(): if the prompt contains numbered <context> passages, return the
      single sentence that best overlaps the question, with its citation - a
      simple *extractive* answerer. Otherwise echo the question.
    """

    name = "mock"

    def __init__(self, dimensions: int = 768) -> None:
        self.dimensions = dimensions

    @property
    def chat_model_id(self) -> str:
        return "mock-extractive"

    @property
    def embedding_model_id(self) -> str:
        return f"mock-hash-{self.dimensions}"

    def complete(self, messages: list[ChatMessage], *, temperature: float = 0.0) -> str:
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        passages = _PASSAGE.findall(last_user)
        if not passages:
            return f"[mock-llm] {last_user[:200]}"

        question = last_user.rsplit("Question:", 1)[-1]
        wanted = set(content_tokens(question))
        best: tuple[int, int, str] | None = None  # (overlap, -passage_no, sentence)
        for number, body in passages:
            for sentence in _SENTENCE.split(" ".join(body.split())):
                overlap = len(wanted & set(content_tokens(sentence)))
                candidate = (overlap, -int(number), sentence)
                if best is None or candidate[:2] > best[:2]:
                    best = candidate
        if best is None or best[0] == 0:
            return "I couldn't find that in the clinic documents."
        return f"{best[2]} [{-best[1]}]"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimensions
        for token in content_tokens(text):
            digest = hashlib.sha256(token.encode()).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        return [v / norm for v in vec] if norm else vec
